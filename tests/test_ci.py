import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts import ci


class SelectionTest(unittest.TestCase):
    def test_merge_diff_covers_both_owners_and_falls_back_on_missing_history(self):
        with tempfile.TemporaryDirectory() as work:
            def git(*args):
                subprocess.run(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.org",
                                *args], cwd=work, check=True)
            git("init", "-q")
            old = "sdks/go/templates/old name.tmpl"
            new = "sdks/rust/templates/new\nname.tmpl"
            for name in (old, new):
                (Path(work) / name).parent.mkdir(parents=True)
            (Path(work) / old).write_text("unchanged")
            git("add", ".")
            git("commit", "-qm", "base")
            git("mv", old, new)
            git("commit", "-qm", "rename")
            changes = ci.changed_paths("HEAD^", work)
            self.assertCountEqual(changes, [old, new])
            self.assertEqual(ci.commands(ci.select(changes))[-1],
                             ["bash", "scripts/test-scaffolds.sh", "go", "rust"])
            for base in ("missing", "HEAD", None, ""):
                self.assertEqual(ci.select(ci.changed_paths(base, work)), set(ci.ENTRIES))

    def test_scoped(self):
        for sdk, path in ci.ENTRIES.items():
            self.assertEqual(ci.select([path + "/templates/example"]), {sdk})
        self.assertEqual(ci.select(["sdks/go/x", "sdks/python/x"]), {"go", "python"})
        self.assertEqual(ci.select(["libraries/java/invocation-api/src/Type.java"]), {"java", "java-lite"})
        self.assertEqual(ci.select(["README.md"]), set())

    def test_shared_and_missing_base(self):
        for inputs in [None, [], ["catalog.yaml"], ["tools/fn-init/template.py"],
                       ["runtime-contract/shared.json"], ["sdks/removed/src/file"]]:
            self.assertEqual(ci.select(inputs), set(ci.ENTRIES))

    def test_commands(self):
        self.assertEqual(ci.commands(set()), [])
        tasks, smoke = ci.commands({"java-lite"})
        self.assertIn(":sdk-java-lite:check", tasks)
        self.assertNotIn(":sdk-java:check", tasks)
        self.assertEqual(smoke, ["bash", "scripts/test-scaffolds.sh", "java-lite"])
        self.assertEqual(ci.commands(set(ci.ENTRIES)), [
            ["./gradlew", "check"], ["bash", "scripts/test-scaffolds.sh"]])

    def test_tag(self):
        workflow = Path(".github/workflows/ci.yml").read_text()
        self.assertIn("github.ref == 'refs/heads/main' && github.event.before", workflow)
        self.assertIn("tags: ['v*']", workflow)
        self.assertIn("python3 -m scripts.ci", workflow)
        self.assertNotIn("contents: write", workflow)
        self.assertNotIn("docker push", workflow)
