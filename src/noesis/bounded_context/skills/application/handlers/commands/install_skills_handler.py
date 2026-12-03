"""Install or refresh the skill stubs (`skills install`)."""

from noesis.bounded_context.skills.application.dtos import SkillInstallDto
from noesis.bounded_context.skills.application.ports import (
    ISkillResourceReader,
    ISkillTargetFilesystem,
)
from noesis.shared_kernel.application.handlers import IHandler
from noesis.utils import FrozenObject


class InstallSkillsCommand(FrozenObject):
    """Install every skill stub this version ships."""


class InstallSkillsHandler(IHandler[InstallSkillsCommand, tuple[SkillInstallDto, ...]]):
    """Writes each stub, skipping those already up to date."""

    def __init__(self, *, resources: ISkillResourceReader, target: ISkillTargetFilesystem) -> None:
        self._resources: ISkillResourceReader = resources
        self._target: ISkillTargetFilesystem = target

    async def handle(self, action: InstallSkillsCommand) -> tuple[SkillInstallDto, ...]:
        """Install the stubs.

        Returns:
            One entry per stub: `created`, `updated` or `unchanged`.

        Raises:
            SkillPathIsLinkError: A skill path is a symbolic link.
            SkillWriteFailedError: A stub cannot be written.
        """
        results: list[SkillInstallDto] = []
        for name, content in sorted(self._resources.read_stubs().items()):
            path: str = self._target.locate(name)
            previous: str | None = self._target.read(name)
            status: str = (
                "created" if previous is None else "unchanged" if previous == content else "updated"
            )
            if status != "unchanged":
                self._target.write(name, content)
            results.append(SkillInstallDto(name=name, path=path, status=status))
        return tuple(results)
