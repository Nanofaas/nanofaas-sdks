import os
from pathlib import Path
import subprocess

from typer.testing import CliRunner

from fn_init.main import app


def test_cli_default_parent_and_alias(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = tmp_path / "settings.gradle"
    settings.write_text("unchanged")
    runner = CliRunner()
    for flag, sdk in [("--sdk", "python"), ("--lang", "java-lite")]:
        result = runner.invoke(app, ["greet", flag, sdk, "--yes"])
        assert result.exit_code == 0, (result.output, result.exception)
        assert (tmp_path / "greet" / sdk / "deploy.yaml").is_file()
    assert settings.read_text() == "unchanged"


def test_wheel(tmp_path):
    root = Path(__file__).resolve().parents[3]
    wheel_dir = tmp_path / "wheel"
    subprocess.run(["uv", "build", "--wheel", "--out-dir", wheel_dir, root], check=True)
    env = tmp_path / "venv"
    subprocess.run(["uv", "venv", env], check=True)
    subprocess.run(["uv", "pip", "install", "--python", env / "bin/python", *wheel_dir.glob("*.whl")], check=True)
    clean = os.environ.copy()
    for key in ("PYTHONPATH", "VIRTUAL_ENV"):
        clean.pop(key, None)
    for sdk in ("java", "java-lite", "python", "rust", "go", "javascript", "bash"):
        subprocess.run([env / "bin/fn-init", "demo", "--sdk", sdk, "-y"], cwd=tmp_path, env=clean, check=True)
        assert (tmp_path / "demo" / sdk / "Dockerfile").exists()
