"""Compare the installed skill stubs with this version's (`skills status`)."""

from noesis.bounded_context.skills.application.dtos import InstalledSkillDto, SkillStatusDto
from noesis.bounded_context.skills.application.ports import (
    ISkillResourceReader,
    ISkillTargetFilesystem,
)
from noesis.shared_kernel.application.handlers import IHandler
from noesis.utils import FrozenObject


class GetSkillsStatusQuery(FrozenObject):
    """Ask how every skill stub this version ships is installed."""


class GetSkillsStatusHandler(IHandler[GetSkillsStatusQuery, tuple[SkillStatusDto, ...]]):
    """Read-only: follows links, never writes."""

    def __init__(self, *, resources: ISkillResourceReader, target: ISkillTargetFilesystem) -> None:
        self._resources: ISkillResourceReader = resources
        self._target: ISkillTargetFilesystem = target

    async def handle(self, action: GetSkillsStatusQuery) -> tuple[SkillStatusDto, ...]:
        """One entry per stub: `current`, `outdated` or `missing`, with the command to fix it."""
        results: list[SkillStatusDto] = []
        for name, content in sorted(self._resources.read_stubs().items()):
            installed: InstalledSkillDto = self._target.inspect(name)
            status: str = (
                "missing"
                if installed.content is None
                else "current"
                if installed.content == content
                else "outdated"
            )
            next_steps: tuple[str, ...] = ()
            if status == "missing":
                next_steps = (
                    "noesis skills install",
                    f"npx skills add p-hzamora/noesis --skill {name} -g",
                )
            elif status == "outdated":
                # `add` from GitHub, not `update`: `update` skips a skill added from a local path.
                next_steps = (
                    (f"npx skills add p-hzamora/noesis --skill {name} -g -y",)
                    if installed.linked
                    else ("noesis skills install",)
                )
            results.append(
                SkillStatusDto(
                    name=name,
                    path=installed.path,
                    status=status,
                    linked=installed.linked,
                    next_steps=next_steps,
                )
            )
        return tuple(results)
