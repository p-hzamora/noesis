"""Wires the Skills context's handlers."""

from dataclasses import dataclass
from pathlib import Path

from noesis.bounded_context.skills.application.handlers import (
    GetSkillGuideHandler,
    GetSkillsStatusHandler,
    InstallSkillsHandler,
    ListSkillGuidesHandler,
    UninstallSkillsHandler,
)
from noesis.bounded_context.skills.application.ports import (
    ISkillResourceReader,
    ISkillTargetFilesystem,
)
from noesis.bounded_context.skills.infrastructure.outbound.filesystem import (
    PackagedSkillResourceReaderAdapter,
    SkillsDirectoryAdapter,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SkillsHandlers:
    """The `skills` actions of one invocation.

    Attributes:
        list_guides: List the packaged guides.
        get_guide: Read one guide.
        install: Write the skill stubs.
        status: Compare the installed stubs with this version's.
        uninstall: Remove the skill stubs.
    """

    list_guides: ListSkillGuidesHandler
    get_guide: GetSkillGuideHandler
    install: InstallSkillsHandler
    status: GetSkillsStatusHandler
    uninstall: UninstallSkillsHandler


def build_skills(*, skills_dir: Path | None = None) -> SkillsHandlers:
    """Wire the skills handlers.

    Args:
        skills_dir: Skills folder to use instead of Claude Code's (`--dir`).

    Returns:
        The wired handlers.
    """
    resources: ISkillResourceReader = PackagedSkillResourceReaderAdapter()
    target: ISkillTargetFilesystem = SkillsDirectoryAdapter(skills_dir)
    return SkillsHandlers(
        list_guides=ListSkillGuidesHandler(resources=resources),
        get_guide=GetSkillGuideHandler(resources=resources),
        install=InstallSkillsHandler(resources=resources, target=target),
        status=GetSkillsStatusHandler(resources=resources, target=target),
        uninstall=UninstallSkillsHandler(resources=resources, target=target),
    )
