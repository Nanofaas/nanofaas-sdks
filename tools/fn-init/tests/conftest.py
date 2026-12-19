import json
import subprocess
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def sdk_version():
    return json.loads((Path(__file__).resolve().parents[3] / "catalog.yaml").read_text())["version"]


@pytest.fixture(autouse=True)
def release(tmp_path, monkeypatch, sdk_version):
    repo = tmp_path / "release"
    repo.mkdir()
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Tests", "-c", "user.email=test@example.com",
                                        *args], cwd=repo, text=True).strip()
    git("init", "-q")
    git("commit", "--allow-empty", "-qm", "Release")
    git("tag", f"v{sdk_version}")
    monkeypatch.setenv("NANOFAAS_SDK_GIT", repo.as_uri())
    return git("rev-parse", "HEAD")
