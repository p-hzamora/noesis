"""Port: the agent skills folder the stubs are installed into."""

import abc

from noesis.bounded_context.skills.application.dtos import InstalledSkillDto


class ISkillTargetFilesystem(abc.ABC):
    """Reads, writes and removes `<skills folder>/<name>/SKILL.md`."""

    @abc.abstractmethod
    def locate(self, name: str) -> str:
        """The `SKILL.md` path of a skill.

        Raises:
            SkillPathIsLinkError: The skill folder or its `SKILL.md` is a symbolic link.
        """
        ...

    @abc.abstractmethod
    def read(self, name: str) -> str | None:
        """The installed `SKILL.md`, or `None` when absent.

        Raises:
            SkillPathIsLinkError: The skill folder or its `SKILL.md` is a symbolic link.
        """
        ...

    @abc.abstractmethod
    def write(self, name: str, content: str) -> None:
        """Write `SKILL.md`, creating the folder.

        Raises:
            SkillPathIsLinkError: The skill folder or its `SKILL.md` is a symbolic link.
            SkillWriteFailedError: The file cannot be written.
        """
        ...

    @abc.abstractmethod
    def remove(self, name: str) -> bool:
        """Remove `SKILL.md` and its folder when left empty.

        Returns:
            True when a file was removed, False when none existed.

        Raises:
            SkillPathIsLinkError: The skill folder or its `SKILL.md` is a symbolic link.
            SkillWriteFailedError: The file cannot be removed.
        """
        ...

    @abc.abstractmethod
    def inspect(self, name: str) -> InstalledSkillDto:
        """The installed copy, read-only: follows links and reports them instead of refusing."""
        ...
