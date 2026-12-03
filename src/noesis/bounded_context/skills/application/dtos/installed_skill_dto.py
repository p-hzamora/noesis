"""What the skills folder holds for one skill."""

from noesis.shared_kernel.application.dtos import BaseDto


class InstalledSkillDto(BaseDto):
    """The installed copy of one skill stub, read without writing or refusing links.

    Attributes:
        path: The `SKILL.md` location.
        content: Its text, or `None` when it is not a file.
        linked: Whether the skill folder or its `SKILL.md` is a symbolic link.
    """

    path: str
    content: str | None
    linked: bool
