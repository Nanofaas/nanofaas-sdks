"""Publish the SDK catalog and its Go module at one verified commit."""
import argparse
import json
import re
import subprocess

REPOSITORY = "Nanofaas/nanofaas-sdks"
DESTINATIONS = {
    prefix + REPOSITORY + suffix
    for prefix in ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
    for suffix in ("", ".git")
}


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def latest_run(sha):
    endpoint = (f"repos/{REPOSITORY}/actions/workflows/ci.yml/runs"
                f"?branch=main&event=push&head_sha={sha}&per_page=1")
    runs = json.loads(subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", endpoint], timeout=30))["workflow_runs"]
    return runs[0] if runs else {}


def release(version, sha, *, push=False):
    if not re.fullmatch(r"[0-9a-f]{40}", sha) or git("rev-parse", "HEAD") != sha:
        raise ValueError("Check out the exact release SHA and supply all 40 characters")
    catalog = json.loads(git("show", f"{sha}:catalog.yaml"))
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version) or catalog["version"] != version:
        raise ValueError("Expected the committed catalog version X.Y.Z without a v prefix")
    destination = git("remote", "get-url", "--push", "--all", "origin")
    if destination not in DESTINATIONS:
        raise ValueError(f"Expected a single origin push URL for {REPOSITORY} on github.com")

    run = latest_run(sha)
    expected = dict(head_sha=sha, head_branch="main", event="push", path=".github/workflows/ci.yml",
                    status="completed", conclusion="success")
    if not expected.items() <= run.items():
        raise ValueError("CI must have succeeded on main for the exact release SHA")

    tags = [f"refs/tags/v{version}", f"refs/tags/sdks/go/v{version}"]
    main = "refs/heads/main"

    def remote_refs():
        lines = git("ls-remote", "--refs", destination, main, *tags).splitlines()
        return {name: commit for commit, name in (line.split("\t") for line in lines)}

    refs = remote_refs()
    if refs.get(main) != sha:
        raise ValueError("Remote main has moved or cannot be verified")
    if any(tag in refs for tag in tags):
        raise ValueError("At least one release tag already exists. Neither tag was changed")
    print(f"Verified {sha} for {', '.join(tags)}")
    if not push:
        print("Preview only. Repeat with --push to publish both tags")
        return

    git("push", "--atomic", "--no-follow-tags", destination, *(f"{sha}:{tag}" for tag in tags))
    refs = remote_refs()
    if not all(refs.get(tag) == sha for tag in tags):
        raise ValueError("Could not verify both remote tags after push. Inspect the remote before retrying")
    print(f"Verified both remote tags at {sha}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="X.Y.Z matching catalog.yaml")
    parser.add_argument("sha", help="Full commit SHA at the tip of main")
    parser.add_argument("--push", action="store_true", help="Publish both tags after verification")
    args = parser.parse_args()
    try:
        release(args.version, args.sha, push=args.push)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Release stopped. {error}\n")
