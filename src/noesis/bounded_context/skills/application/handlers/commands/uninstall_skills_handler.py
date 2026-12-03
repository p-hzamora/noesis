"""Remove the skill stubs (`skills uninstall`)."""

from noesis.bounded_context.skills.application.dtos import SkillInstallDto
from noesis.bounded_context.skills.application.ports import (
    ISkillResourceReader,
    ISkillTargetFilesystem,
)
from noesis.shared_kernel.application.handlers import IHandler
from noesis.utils import FrozenObject


class UninstallSkillsCommand(FrozenObject):
    """Remove every skill stub this version ships."""


class UninstallSkillsHandler(IHandler[UninstallSkillsCommand, tuple[SkillInstallDto, ...]]):
    """Removes each stub that is installed."""

    def __init__(self, *, resources: ISkillResourceReader, target: ISkillTargetFilesystem) -> None:
        self._resources: ISkillResourceReader = resources
        self._target: ISkillTargetFilesystem = target

    async def handle(self, action: UninstallSkillsCommand) -> tuple[SkillInstallDto, ...]:
        """Remove the stubs.

        Returns:
            One entry per stub: `removed` or `absent`.

        Raises:
            SkillPathIsLinkError: A skill path is a symbolic link.
            SkillWriteFailedError: A stub cannot be removed.
        """
        results: list[SkillInstallDto] = []
        for name in sorted(self._resources.read_stubs()):
            path: str = self._target.locate(name)
            status: str = "removed" if self._target.remove(name) else "absent"
            results.append(SkillInstallDto(name=name, path=path, status=status))
        return tuple(results)
