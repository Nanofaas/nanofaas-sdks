import json
from pathlib import Path

import pytest
import yaml

from fn_init.generator import generate_function, render, to_class_name, to_package


def test_to_class_name_simple():
    assert to_class_name("greet") == "Greet"

def test_to_class_name_kebab():
    assert to_class_name("word-stats") == "WordStats"

def test_to_class_name_underscore():
    assert to_class_name("json_transform") == "JsonTransform"

def test_to_class_name_multi_segment():
    assert to_class_name("my-cool-fn") == "MyCoolFn"


# --- to_package ---

def test_to_package_simple():
    assert to_package("greet") == "it.unimib.datai.nanofaas.examples.greet"

def test_to_package_strips_hyphens():
    assert to_package("word-stats") == "it.unimib.datai.nanofaas.examples.wordstats"

def test_to_package_strips_underscores():
    assert to_package("json_transform") == "it.unimib.datai.nanofaas.examples.jsontransform"


# --- render ---

def test_render_replaces_placeholder():
    assert render("Hello, {{NAME}}!", {"NAME": "world"}) == "Hello, world!"

def test_render_multiple_placeholders():
    result = render("{{A}} and {{B}}", {"A": "foo", "B": "bar"})
    assert result == "foo and bar"

def test_render_no_match_unchanged():
    assert render("no placeholders", {"X": "y"}) == "no placeholders"



def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_append(tmp_path):
    python = generate_function("greet", "python", tmp_path)
    assert python == tmp_path / "greet/python"
    (python / "handler.py").write_text("local edits")
    (python.parent / "tests/correctness.json").write_text("my tests")
    before = snapshot(python.parent)
    generate_function("greet", "rust", tmp_path)
    assert before.items() <= snapshot(python.parent).items()
    assert (python.parent / "rust/src/main.rs").exists()


@pytest.mark.parametrize("problem", ["duplicate", "mismatch", "symlink", "empty", "wrong-schema", "descriptor-link"])
def test_reject(tmp_path, problem):
    directory = generate_function("greet", "python", tmp_path)
    manifest = directory.parent / "function.yaml"
    if problem == "mismatch":
        manifest.write_text("schemaVersion: 1\nname: other\n")
    if problem == "wrong-schema":
        manifest.write_text("schemaVersion: 2\nname: greet\n")
    if problem == "symlink":
        (directory.parent / "rust").symlink_to(tmp_path / "absent")
    if problem == "descriptor-link":
        manifest.rename(tmp_path / "other")
        manifest.symlink_to(tmp_path / "other")
    if problem == "empty":
        (directory.parent / "rust").mkdir()
    before = snapshot(tmp_path / "greet")
    with pytest.raises(ValueError):
        generate_function("greet", "python" if problem == "duplicate" else "rust", tmp_path)
    assert snapshot(tmp_path / "greet") == before
    assert not (tmp_path / "absent").exists()


@pytest.mark.parametrize("name", ["../bad", "Foo", "a--b", "a-", "a/b", "0x", "a\n"])
def test_invalid_name(tmp_path, name):
    with pytest.raises(ValueError):
        generate_function(name, "python", tmp_path / "new")
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize("sdk", ["java", "java-lite", "python", "javascript", "go", "rust", "bash"])
def test_scaffold(tmp_path, release, sdk_version, sdk):
    impl = generate_function("test-one", sdk, tmp_path, vscode=True)
    family = yaml.safe_load((impl.parent / "function.yaml").read_text())
    assert family["version"] == "0.1.0" and family["name"] == "test-one"
    deploy = yaml.safe_load((impl / "deploy.yaml").read_text())
    assert deploy["sdkSource"]["rev"] == release
    assert deploy["sdkSource"]["version"] == sdk_version
    assert deploy["x-cli"]["build"]["context"] == "."
    assert deploy["x-cli"]["build"]["dockerfile"] == "Dockerfile"
    assert deploy["catalog"]["runtime"] == ("exec" if sdk == "bash" else sdk)
    assert (impl / "Dockerfile").exists()
    assert (impl / ".vscode/settings.json").exists()
    assert (impl / "prepare.sh").stat().st_mode & 0o111
    assert not any(b"{{" in data for f, data in snapshot(impl).items() if f.suffix != ".jar")
    assert json.loads((impl.parent / "payloads/missing-input.json").read_text())["expectedStatusCode"] == 422
    if sdk in ("java", "java-lite"):
        settings = (impl / "settings.gradle").read_text()
        assert "NANOFAAS_SDK" not in settings
        assert "includeBuild('.nanofaas/sdk')" in settings
        assert (impl / "gradlew").stat().st_mode & 0o111
        assert (impl / "gradle/wrapper/gradle-wrapper.jar").is_file()
        assert next(impl.glob("src/test/**/*HandlerTest.java")).name == "TestOneHandlerTest.java"
    if sdk == "bash":
        assert (impl / "handler.sh").stat().st_mode & 0o111
    if sdk == "python":
        assert (impl / "Dockerfile").read_text().count("python:3.12-alpine") == 2


@pytest.mark.parametrize("catalog", [True, False])
def test_external(tmp_path, catalog):
    root = tmp_path / "external"
    base = root / "impl" if catalog else root
    templates = base / "templates"
    templates.mkdir(parents=True)
    (base / "sdk.yaml").write_text("schemaVersion: 1\nid: python\nruntime: python\ntemplates: templates\nversion: 2.0.0\n")
    if catalog:
        (root / "catalog.yaml").write_text("schemaVersion: 1\nversion: 2.0.0\nentries:\n  python: {path: impl}\n")
    (templates / "handler.py.tmpl").write_text("external {{FUNCTION_NAME}}")
    (templates / "prepare.sh.tmpl").write_text("touch should-never-run")
    impl = generate_function("hello", "python", tmp_path, sdk_root=root)
    assert (impl / "handler.py").read_text() == "external hello"
    assert not (impl / "should-never-run").exists()
    assert not (impl / "Dockerfile").exists()
    (templates / "handler.py.tmpl").unlink()
    (templates / "prepare.sh.tmpl").unlink()
    with pytest.raises(ValueError):
        generate_function("oops", "python", tmp_path, sdk_root=root)
    assert not (tmp_path / "oops").exists()
    (templates / "link.tmpl").symlink_to(base / "sdk.yaml")
    with pytest.raises(ValueError):
        generate_function("link", "python", tmp_path, sdk_root=root)
    assert not (tmp_path / "link").exists()

@pytest.mark.parametrize("name", ["yes", "on", "null"])
def test_yaml_names_remain_strings(tmp_path, name):
    impl = generate_function(name, "python", tmp_path)
    deploy = yaml.safe_load((impl / "deploy.yaml").read_text())
    assert deploy["name"] == deploy["catalog"]["family"] == name


def test_java_keyword(tmp_path):
    impl = generate_function("class", "java", tmp_path)
    handler = next(impl.rglob("ClassHandler.java"))
    assert handler.parent.name == "class_"
    assert handler.read_text().startswith("package it.unimib.datai.nanofaas.examples.class_;")


def test_external_git_catalog(tmp_path, release):
    root = tmp_path / "release"
    (root / "catalog.yaml").write_text("schemaVersion: 1\nversion: 2.0.0\nentries:\n  java: {path: impl}\n")
    base = root / "impl"
    templates = base / "templates"
    templates.mkdir(parents=True)
    (base / "sdk.yaml").write_text("schemaVersion: 1\nid: java\nruntime: java\ntemplates: templates\n")
    (templates / "build.gradle.tmpl").write_text("{{SDK_GIT}}@{{SDK_REV}}")
    impl = generate_function("demo", "java", tmp_path, sdk_root=root)
    assert (impl / "build.gradle").read_text() == f"{root.as_uri()}@{release}"
    assert (impl / "gradlew").is_file()
    assert yaml.safe_load((impl / "deploy.yaml").read_text())["sdkSource"]["rev"] == release


def test_unresolved_pin_does_not_create_project(tmp_path):
    root = tmp_path / "external"
    templates = root / "templates"
    templates.mkdir(parents=True)
    (root / "sdk.yaml").write_text("schemaVersion: 1\nid: python\nruntime: python\ntemplates: templates\nversion: 2.0.0\n")
    (templates / "pyproject.toml.tmpl").write_text("{{SDK_GIT}}@{{SDK_REV}}")
    with pytest.raises(ValueError, match="Git"):
        generate_function("demo", "python", tmp_path, sdk_root=root)
    assert not (tmp_path / "demo").exists()


def test_no_release_no_output(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOFAAS_SDK_GIT", (tmp_path / "missing").as_uri())
    with pytest.raises(ValueError, match="SDK tag"):
        generate_function("demo", "rust", tmp_path)
    assert not (tmp_path / "demo").exists()
