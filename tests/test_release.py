import json
import subprocess
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

from scripts import release


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(chdir(root))
        self.remote = str(root / "server.git")
        self.git("init", "--bare", "-q", self.remote)
        self.git("init", "-q", "-b", "main", "sdk")
        self.enterContext(chdir(root / "sdk"))
        self.git("remote", "add", "origin", self.remote)
        Path("catalog.yaml").write_text(json.dumps({"version": "1.2.3"}))
        self.git("add", "catalog.yaml")
        self.git("commit", "-qm", "release")
        self.git("push", "-q", "origin", "main")
        self.sha = self.git("rev-parse", "HEAD")
        self.enterContext(patch.object(release, "DESTINATIONS", {self.remote}))
        self.ci = self.enterContext(patch.object(release, "latest_run"))
        self.ci.return_value = dict(head_sha=self.sha, head_branch="main", event="push",
                                    path=".github/workflows/ci.yml", status="completed", conclusion="success")

    @staticmethod
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=test", "-c", "user.email=t@example.org",
                                        *args], text=True).strip()

    def tags(self):
        return self.git("ls-remote", "--refs", "--tags", "origin")

    def test_preview_then_atomic_push_and_no_overwrite(self):
        release.release("1.2.3", self.sha)
        self.assertEqual(self.tags(), "")
        release.release("1.2.3", self.sha, push=True)
        self.assertEqual(self.tags().splitlines(), [
            self.sha + "\trefs/tags/sdks/go/v1.2.3", self.sha + "\trefs/tags/v1.2.3"])
        self.assertEqual(self.git("tag"), "")
        with self.assertRaisesRegex(ValueError, "tag"):
            release.release("1.2.3", self.sha, push=True)

    def test_version_sha_and_destination(self):
        for version, sha in [("1.2.4", self.sha), ("v1.2.3", self.sha), ("1.2.3", self.sha[:8]),
                             ("1.2.3", "0" * 40)]:
            with self.subTest(version=version, sha=sha), self.assertRaises(ValueError):
                release.release(version, sha, push=True)
        self.git("remote", "set-url", "--push", "origin", "wrong")
        with self.assertRaisesRegex(ValueError, "origin"):
            release.release("1.2.3", self.sha, push=True)
        self.assertEqual(self.tags(), "")

    def test_remote_main_has_advanced(self):
        self.git("commit", "-qm", "next", "--allow-empty")
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "--detach", self.sha)
        with self.assertRaisesRegex(ValueError, "main"):
            release.release("1.2.3", self.sha, push=True)
        self.assertEqual(self.tags(), "")

    def test_no_other_ci_evidence_authorizes_a_release(self):
        good = self.ci.return_value
        for field, value in (("head_sha", "0" * 40), ("head_branch", "other"), ("event", "pull_request"),
                             ("path", "other.yml"), ("status", "in_progress"), ("conclusion", "failure")):
            self.ci.return_value = {**good, field: value}
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "CI"):
                release.release("1.2.3", self.sha, push=True)
        self.ci.return_value = {}
        with self.assertRaisesRegex(ValueError, "CI"):
            release.release("1.2.3", self.sha, push=True)
        self.assertEqual(self.tags(), "")

    def test_preexisting_go_tag_blocks_catalog_tag(self):
        self.git("push", "-q", "origin", "HEAD:refs/tags/sdks/go/v1.2.3")
        with self.assertRaisesRegex(ValueError, "tag"):
            release.release("1.2.3", self.sha, push=True)
        self.assertEqual(self.tags(), self.sha + "\trefs/tags/sdks/go/v1.2.3")

    def test_rejected_go_tag_rolls_back_both(self):
        hook = Path(self.remote, "hooks/update")
        hook.write_text('#!/bin/sh\n[ "$1" != "refs/tags/sdks/go/v1.2.3" ]\n')
        hook.chmod(0o755)
        with self.assertRaises(subprocess.CalledProcessError):
            release.release("1.2.3", self.sha, push=True)
        self.assertEqual(self.tags(), "")
