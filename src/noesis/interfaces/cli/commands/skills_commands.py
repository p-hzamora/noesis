"""`noesis skills`: version-matched guides that installed agent skills load at run time."""

import asyncio
from pathlib import Path
from typing import Annotated

import typer

from noesis.bounded_context.skills.application.dtos import (
    SkillGuideDto,
    SkillInstallDto,
    SkillStatusDto,
)
from noesis.bounded_context.skills.application.handlers import (
    GetSkillGuideQuery,
    GetSkillsStatusQuery,
    InstallSkillsCommand,
    ListSkillGuidesQuery,
    UninstallSkillsCommand,
)
from noesis.interfaces.cli import output
from noesis.interfaces.cli.bootstrap import SkillsHandlers, build_skills
from noesis.interfaces.cli.options import JsonOption
from noesis.interfaces.cli.responses import (
    SkillGuideListResponse,
    SkillGuideResponse,
    SkillInstallListResponse,
    SkillInstallResponse,
    SkillStatusListResponse,
    SkillStatusResponse,
)

SkillsDirOption = Annotated[
    Path | None,
    typer.Option(
        "--dir",
        file_okay=False,
        help="Agent skills folder (default: $CLAUDE_CONFIG_DIR/skills or ~/.claude/skills).",
    ),
]

skills_app: typer.Typer = typer.Typer(
    help=(
        "Agent skill: install the stub, and serve the guide it loads (`noesis skills get noesis`) "
        "and its references on demand "
        "(`noesis skills get noesis --reference references/<name>.md`)."
    ),
    no_args_is_help=True,
)


def _install_response(results: tuple[SkillInstallDto, ...]) -> SkillInstallListResponse:
    return SkillInstallListResponse(
        skills=tuple(SkillInstallResponse.model_validate(result) for result in results)
    )


@skills_app.command("list")
def list_guides(as_json: JsonOption = False) -> None:
    """List the guides this noesis version ships, with their references."""
    guides: tuple[SkillGuideDto, ...] = asyncio.run(
        build_skills().list_guides.handle(ListSkillGuidesQuery())
    )
    output.emit(
        SkillGuideListResponse(
            guides=tuple(SkillGuideResponse.model_validate(guide) for guide in guides)
        )
    )


@skills_app.command("get")
def get_guide(
    name: Annotated[str, typer.Argument(help="Guide name, e.g. `noesis`.")],
    reference: Annotated[
        str | None,
        typer.Option(
            "--reference",
            help=(
                "Reference to load, as the guide's References table shows it "
                "(`references/<name>.md`) or bare (`<name>`); omit for the guide."
            ),
        ),
    ] = None,
    as_json: JsonOption = False,
) -> None:
    """Print a guide (what an agent reads before using noesis), or one of its references."""
    if reference is not None and not reference.strip():
        raise typer.BadParameter(
            "Give a non-empty reference, e.g. `references/capture.md`, or leave it out.",
            param_hint="--reference",
        )
    guide: SkillGuideDto = asyncio.run(
        build_skills().get_guide.handle(GetSkillGuideQuery(name=name, reference=reference))
    )
    output.emit(SkillGuideResponse.model_validate(guide))


@skills_app.command("install")
def install_skills(skills_dir: SkillsDirOption = None, as_json: JsonOption = False) -> None:
    """Install or refresh the agent skill stub (safe to re-run; run again after upgrading)."""
    handlers: SkillsHandlers = build_skills(skills_dir=skills_dir)
    output.emit(_install_response(asyncio.run(handlers.install.handle(InstallSkillsCommand()))))


@skills_app.command("status")
def skills_status(skills_dir: SkillsDirOption = None, as_json: JsonOption = False) -> None:
    """Check whether the installed skill stub matches this version (read-only; follows links)."""
    handlers: SkillsHandlers = build_skills(skills_dir=skills_dir)
    results: tuple[SkillStatusDto, ...] = asyncio.run(
        handlers.status.handle(GetSkillsStatusQuery())
    )
    output.emit(
        SkillStatusListResponse(
            skills=tuple(SkillStatusResponse.model_validate(result) for result in results)
        )
    )


@skills_app.command("uninstall")
def uninstall_skills(skills_dir: SkillsDirOption = None, as_json: JsonOption = False) -> None:
    """Remove the agent skill stub that `skills install` wrote (safe to re-run)."""
    handlers: SkillsHandlers = build_skills(skills_dir=skills_dir)
    output.emit(_install_response(asyncio.run(handlers.uninstall.handle(UninstallSkillsCommand()))))
