from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path

import yaml

SDKS = ("java", "java-lite", "python", "go", "javascript", "bash", "rust")
NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
JAVA_RESERVED = frozenset("""
    abstract assert boolean break byte case catch char class const continue default do double
    else enum extends final finally float for goto if implements import instanceof int interface
    long native new package private protected public return short static strictfp super switch
    synchronized this throw throws transient try void volatile while true false null
""".split())
REPOSITORY = "https://github.com/Nanofaas/nanofaas-sdks"
ASSETS = Path(str(files("fn_init").joinpath("assets")))


def to_class_name(name: str) -> str:
    return "".join(word.capitalize() for word in re.split(r"[-_]", name))


def to_package(name: str) -> str:
    clean = re.sub(r"[-_]", "", name)
    if clean in JAVA_RESERVED:
        clean += "_"
    return f"it.unimib.datai.nanofaas.examples.{clean}"


def render(text: str, placeholders: dict[str, str]) -> str:
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: placeholders.get(m[1], m[0]), text)


def _descriptor(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing or linked descriptor {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
        raise ValueError(f"Expected schemaVersion 1 in {path}")
    return data


def _directory(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("Invalid SDK directory")
    folder = root / relative
    if not folder.is_dir() or folder.resolve() != folder:
        raise ValueError(f"Missing or linked SDK directory {relative}")
    return folder


def _external(root: Path, sdk: str) -> tuple[Path, dict]:
    root = root.resolve(strict=True)
    checkout = root
    catalog = root / "catalog.yaml"
    release = None
    if catalog.exists() or catalog.is_symlink():
        data = _descriptor(catalog)
        entries = data.get("entries")
        if not isinstance(entries, dict) or not isinstance(entries.get(sdk), dict):
            raise ValueError(f"No {sdk} in {catalog}")
        release = data.get("version")
        root = _directory(root, entries[sdk].get("path"))
    spec = _descriptor(root / "sdk.yaml")
    if spec.get("id") != sdk or spec.get("runtime") != ("exec" if sdk == "bash" else sdk):
        raise ValueError("SDK identity or runtime mismatch")
    release = release or spec.get("version")
    if not isinstance(release, str) or not re.fullmatch(r"\d+\.\d+\.\d+", release) or spec.get("version", release) != release:
        raise ValueError("Invalid or conflicting SDK version")
    templates = _directory(root, spec.get("templates"))
    if (checkout / ".git").exists():
        revision = subprocess.check_output(
            ["git", "-C", str(checkout), "rev-parse", "--verify", "HEAD"], text=True
        ).strip()
        return templates, {"git": checkout.as_uri(), "rev": revision, "version": release}
    return templates, {"path": str(root), "version": release}


def _release() -> dict:
    git = os.getenv("NANOFAAS_SDK_GIT", REPOSITORY)
    if not re.fullmatch(r"(?:https://|file:///)[\w./%~+-]+", git):
        raise ValueError("Expected an HTTPS or local file SDK repository")
    release = version("fn-init")
    tag = f"refs/tags/v{release}"
    try:
        refs = subprocess.check_output(
            ["git", "ls-remote", "--exit-code", git, tag, tag + "^{}"],
            text=True, timeout=30, stderr=subprocess.PIPE,
        )
    except subprocess.SubprocessError as error:
        raise ValueError(f"Cannot resolve SDK tag v{release} at {git}") from error
    commits = {ref: sha for sha, ref in (line.split() for line in refs.splitlines())}
    sha = commits.get(tag + "^{}", commits.get(tag, ""))
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError(f"Missing SDK tag v{release}")
    return {"git": git, "rev": sha, "version": release}


def _write_templates(source: Path, target: Path, values: dict[str, str], vscode: bool) -> None:
    written = 0
    for template in sorted(source.rglob("*")):
        if template.is_symlink():
            raise ValueError("Template symlinks are not allowed")
        if template.suffix != ".tmpl" or not template.is_file():
            continue
        relative = template.relative_to(source).with_suffix("")
        if relative.parts[0] == "vscode":
            if not vscode:
                continue
            relative = Path(".vscode", *relative.parts[1:])
        name = Path(render(str(relative), values))
        if name.is_absolute() or ".." in name.parts or any(part.lower() == ".git" for part in name.parts):
            raise ValueError(f"Unsafe template destination {name}")
        content = template.read_text(encoding="utf-8")
        if not values["SDK_REV"] and re.search(r"\{\{SDK_(GIT|REV)\}\}", content):
            raise ValueError(f"{relative} requires a Git checkout as --sdk-root")
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("x", encoding="utf-8") as file:
            file.write(render(content, values))
        if dest.suffix == ".sh":
            dest.chmod(0o755)
        written += 1
    if not written:
        raise ValueError("No templates for requested SDK")


def _family(root: Path, name: str) -> None:
    manifest = {"schemaVersion": 1, "name": name, "version": "0.1.0", "description": f"{name} function"}
    (root / "function.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False))
    cases = {
        "happy-path": {"input": {"text": "hello"}, "expected": {"result": "ok"}},
        "missing-input": {"input": {}, "expected": {"error": "Field 'text' is required and must be non-empty"},
                          "expectedStatusCode": 422},
    }
    (root / "tests").mkdir()
    (root / "payloads").mkdir()
    (root / "tests/correctness.json").write_text(json.dumps(list(cases.values()), indent=2) + "\n")
    for title, case in cases.items():
        (root / "payloads" / f"{title}.json").write_text(json.dumps(case, indent=2) + "\n")


def generate_function(name: str, sdk: str, out: Path, *, vscode: bool = False,
                      sdk_root: Path | None = None) -> Path:
    if not NAME.fullmatch(name) or sdk not in SDKS:
        raise ValueError("Invalid function name or SDK")
    parent = out.resolve()
    family = parent / name
    target = family / sdk
    if family.is_symlink() or target.is_symlink() or target.exists():
        raise ValueError(f"Destination is occupied or linked: {target}")
    append = family.exists()
    if append:
        manifest = _descriptor(family / "function.yaml")
        if manifest.get("name") != name or manifest.get("kind", "function") != "function":
            raise ValueError(f"Incompatible family {family}")
    templates, pin = _external(sdk_root, sdk) if sdk_root is not None else (ASSETS / sdk, _release())
    package = to_package(name)
    values = {
        "FUNCTION_NAME": name, "CLASS_NAME": to_class_name(name),
        "PACKAGE": package, "PACKAGE_PATH": package.replace(".", "/"),
        "SDK_VERSION": pin["version"], "SDK_GIT": pin.get("git", ""),
        "SDK_REV": pin.get("rev", ""), "SDK_PATH": str(templates.parent) if sdk_root else "",
        "LANG": sdk, "RUNTIME": "exec" if sdk == "bash" else sdk,
        "IMAGE_TAG": f"nanofaas/{sdk}-{name}:latest",
    }
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix=".fn-init-") as tmp:
        staged = Path(tmp) / name
        impl = staged / sdk
        impl.mkdir(parents=True)
        if not append:
            _family(staged, name)
        _write_templates(templates, impl, values, vscode)
        if (sdk in ("java", "java-lite") and (impl / "build.gradle").is_file()
                and not (impl / "gradlew").exists() and not (impl / "gradle/wrapper").exists()):
            shutil.copytree(ASSETS / "wrapper", impl, dirs_exist_ok=True)
            (impl / "gradlew").chmod(0o755)
        deploy = impl / "deploy.yaml"
        if not deploy.exists():
            deploy.write_text(yaml.safe_dump({"name": name, "image": values["IMAGE_TAG"], "executionMode": "DEPLOYMENT",
                                             "x-cli": {"build": {"context": ".", "dockerfile": "Dockerfile"}}}))
        data = yaml.safe_load(deploy.read_text())
        if not isinstance(data, dict):
            raise ValueError("Invalid deploy.yaml template")
        data["sdkSource"] = pin
        deploy.write_text(yaml.safe_dump(data, sort_keys=False))
        destination = target if append else family
        if destination.exists() or destination.is_symlink() or family.is_symlink():
            raise ValueError("Destination changed during generation")
        (impl if append else staged).rename(destination)
    return target
