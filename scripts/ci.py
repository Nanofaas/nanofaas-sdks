"""Select SDK tests and generated-function smoke checks from the merge diff."""
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
ENTRIES = {name: entry["path"] for name, entry in
           json.loads((ROOT / "catalog.yaml").read_text())["entries"].items()}
TASKS = {
    "java": ":sdk-java:check", "java-lite": ":sdk-java-lite:check",
    "go": "testGo", "javascript": "testJavaScript", "python": "testPython",
    "rust": "testRust", "bash": "testWatchdog",
}


def select(changes):
    if not changes:
        return set(ENTRIES)
    selected = set()
    for path in changes:
        if path == "README.md" or (path.startswith("docs/") and path.endswith(".md")):
            continue
        if path.startswith("libraries/java/"):
            selected.update(["java", "java-lite"])
            continue
        matches = {sdk for sdk, directory in ENTRIES.items() if path.startswith(directory + "/")}
        if not matches:
            return set(ENTRIES)
        selected.update(matches)
    return selected


def commands(selected):
    if not selected:
        return []
    if selected == set(ENTRIES):
        tasks = ["check"]
        smoke = []
    else:
        tasks = ["testCatalog", "testGenerator", "testContracts"]
        if selected & {"java", "java-lite"}:
            tasks += [":handler-api:check", ":invocation-api:check", ":logging-runtime:check"]
        tasks.extend(TASKS[sdk] for sdk in sorted(selected))
        smoke = sorted(selected)
    steps = [["./gradlew", *tasks]]
    if "bash" in selected:
        steps.append(["bash", "runtimes/watchdog/test-local.sh"])
    steps.append(["bash", "scripts/test-scaffolds.sh", *smoke])
    return steps


def changed_paths(base, cwd=ROOT):
    if not base:
        return None
    diff = subprocess.run(
        ["git", "diff", "--no-renames", "--name-only", "-z", base, "HEAD", "--"],
        cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if diff.returncode:
        return None
    return [os.fsdecode(name) for name in diff.stdout.split(b"\0") if name]


if __name__ == "__main__":
    changes = changed_paths(os.environ.get("PR_BASE"))
    for command in commands(select(changes)):
        print(*command, flush=True)
        subprocess.run(command, cwd=ROOT, check=True)
