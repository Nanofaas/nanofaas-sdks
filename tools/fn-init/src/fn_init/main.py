from pathlib import Path
import subprocess

import typer
import yaml

from fn_init import generator, wizard

app = typer.Typer(add_completion=False, help="Scaffold a NanoFaaS function.")


@app.command()
def main(
    name: str | None = typer.Argument(None, help="Function name"),
    sdk: str | None = typer.Option(None, "--sdk", "--lang", help=", ".join(generator.SDKS)),
    out: Path | None = typer.Option(None, "--out", help="Parent of the function family"),
    sdk_root: Path | None = typer.Option(None, "--sdk-root", help="Use templates from this SDK or catalog"),
    vscode: bool = typer.Option(False, "--vscode", help="Generate VS Code project files"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
):
    if name is None:
        if yes:
            raise typer.BadParameter("A function name is required with --yes")
        wizard.show_welcome()
        name = wizard.ask_name()
        sdk = sdk or wizard.ask_lang()
        out = out or wizard.ask_out(str(Path.cwd()))
        vscode = vscode or wizard.ask_vscode()
    sdk = sdk or "java"
    out = out or Path.cwd()
    if not generator.NAME.fullmatch(name) or sdk not in generator.SDKS:
        raise typer.BadParameter("Invalid function name or SDK")
    if not yes:
        wizard.show_summary(out / name / sdk, sdk, vscode)
        if not wizard.confirm_proceed():
            raise typer.Abort()
    try:
        target = generator.generate_function(name, sdk, out, vscode=vscode, sdk_root=sdk_root)
    except (ValueError, OSError, yaml.YAMLError, subprocess.SubprocessError) as error:
        typer.echo(f"Generation failed: {error}", err=True)
        raise typer.Exit(1) from error
    wizard.show_next_steps(name, sdk, target)


def entry() -> None:
    app()
