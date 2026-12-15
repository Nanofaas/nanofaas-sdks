import subprocess

import pytest


@pytest.fixture(autouse=True)
def release(tmp_path, monkeypatch):
    repo = tmp_path / "release"
    repo.mkdir()
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Tests", "-c", "user.email=test@example.com",
                                        *args], cwd=repo, text=True).strip()
    git("init", "-q")
    git("commit", "--allow-empty", "-qm", "Release")
    git("tag", "v0.24.0")
    monkeypatch.setenv("NANOFAAS_SDK_GIT", repo.as_uri())
    return git("rev-parse", "HEAD")
