"""The `noesis` command: root Typer application, global options, and error handling."""

import sys
from collections.abc import Sequence
from typing import Annotated

import typer

from noesis import __version__
from noesis.exceptions import AppException, ExitCodeEnum
from noesis.interfaces.cli import commands

from . import output
from .banner import BannerGroup
from .options import EnvFileOption
from .state import CliState

PROGRAM: str = "noesis"
EPILOG: str = (
    "Use --help for options. Commands with results accept --json. The hook reads JSON from stdin. "
    "Exit codes: 0 ok, 1 the operation failed, 2 invalid command line."
)

CAPTURE = "Capture: bring finished work and knowledge in"
MEMORY = "Memory: curate, review and maintain what is stored"
RECALL = "Recall: find what is already known"
SETUP = "Setup: install, configure and check noesis"


class RootGroup(BannerGroup):
    """The root group: banner plus the panel order of the help page."""

    command_order = (
        "capture", "remember", "import",
        "curate", "review", "consolidation", "assertion", "record", "store", "index", "catalog",
        "search",
        "doctor", "config", "update", "integrate", "skills", "hook",
    )  # fmt: skip


app: typer.Typer = typer.Typer(
    name=PROGRAM,
    cls=RootGroup,
    help="Capture finished agent work, curate what is worth keeping, and store it as knowledge records.",
    epilog=EPILOG,
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
    add_completion=False,
    pretty_exceptions_enable=False,
)
app.add_typer(commands.capture_app, name="capture", rich_help_panel=CAPTURE)
app.command("remember", rich_help_panel=CAPTURE)(commands.remember)
app.add_typer(commands.import_app, name="import", rich_help_panel=CAPTURE)

app.add_typer(commands.curate_app, name="curate", rich_help_panel=MEMORY)
app.add_typer(commands.review_app, name="review", rich_help_panel=MEMORY)
app.add_typer(commands.consolidation_app, name="consolidation", rich_help_panel=MEMORY)
app.add_typer(commands.assertion_app, name="assertion", rich_help_panel=MEMORY)
app.add_typer(commands.record_app, name="record", rich_help_panel=MEMORY)
app.add_typer(commands.store_app, name="store", rich_help_panel=MEMORY)
app.add_typer(commands.index_app, name="index", rich_help_panel=MEMORY)
app.add_typer(commands.catalog_app, name="catalog", rich_help_panel=MEMORY)

app.command("search", rich_help_panel=RECALL)(commands.search)

app.command("doctor", rich_help_panel=SETUP)(commands.doctor)
app.add_typer(commands.config_app, name="config", rich_help_panel=SETUP)
app.add_typer(commands.update_app, name="update", rich_help_panel=SETUP)
app.add_typer(commands.integrate_app, name="integrate", rich_help_panel=SETUP)
app.add_typer(commands.skills_app, name="skills", rich_help_panel=SETUP)
app.add_typer(commands.hook_app, name="hook", rich_help_panel=SETUP)


def _print_version(enabled: bool) -> None:
    """Eager `--version` callback."""
    if enabled:
        sys.stdout.write(f"{PROGRAM} {__version__}\n")
        raise typer.Exit()


@app.callback()
def root(
    context: typer.Context,
    env_file: EnvFileOption = None,
    version: Annotated[
        bool,
        typer.Option(
            "--version", help="Show the version and exit.", callback=_print_version, is_eager=True
        ),
    ] = False,
) -> None:
    """Capture finished agent work, curate what is worth keeping, and store it as knowledge records."""
    context.obj = CliState(env_file=env_file)


def run(argv: Sequence[str]) -> int:
    """Run one command line and return its exit code (the testable entry point).

    Args:
        argv: Arguments after the program name.

    Returns:
        The exit code (see `ExitCodeEnum`).
    """
    with output.output_scope():
        try:
            result: object = app(args=list(argv), prog_name=PROGRAM, standalone_mode=False)
        except typer.Abort:
            return ExitCodeEnum.FAILURE
        except typer.TyperException as error:  # usage errors raised by Typer's bundled click
            show: object = getattr(error, "show", None)
            if callable(show):
                show()
            return int(getattr(error, "exit_code", ExitCodeEnum.USAGE))
        except AppException as error:
            output.emit_error(error)
            return error.exit_code
        return result if isinstance(result, int) else ExitCodeEnum.OK


def main() -> None:
    """Console-script entry point."""
    sys.exit(run(sys.argv[1:]))
