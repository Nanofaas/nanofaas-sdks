from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.prompt import Confirm, Prompt

from fn_init.generator import NAME, SDKS

console = Console()


def show_welcome() -> None:
    console.print("[bold]NanoFaaS function scaffolding[/]")


def ask_name() -> str:
    while True:
        name = Prompt.ask("Function name")
        if NAME.fullmatch(name):
            return name
        console.print("Start with a letter and use lowercase letters, digits and single hyphens.")


def ask_lang() -> str:
    return Prompt.ask("SDK", choices=list(SDKS), default="java")


def ask_out(default: str) -> Path:
    return Path(Prompt.ask("Parent directory", default=default)).expanduser()


def ask_vscode() -> bool:
    return Confirm.ask("Generate VS Code files?", default=False)


def show_summary(output_dir: Path, lang: str, vscode: bool) -> None:
    extra = " with VS Code configuration" if vscode else ""
    console.print(f"Create {lang} implementation in {escape(str(output_dir))}{extra}")


def confirm_proceed() -> bool:
    return Confirm.ask("Proceed?", default=True)


def show_next_steps(name: str, lang: str, output_dir: Path) -> None:
    command = {
        "java": "./gradlew test bootJar", "java-lite": "./gradlew test installDist",
        "python": "uv run pytest", "go": "go test ./...", "javascript": "npm test",
        "bash": "bash tests/test_handler.sh", "rust": "cargo test --locked",
    }[lang]
    console.print(f"Created {name} in {escape(str(output_dir))}")
    if (output_dir / "prepare.sh").exists():
        console.print(f"Review prepare.sh, then run ./prepare.sh and {command} in that directory.")
    console.print("Deploy with nanofaas deploy -f deploy.yaml")
