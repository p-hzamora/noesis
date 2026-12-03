"""How one installed skill stub compares with this version's."""

from noesis.shared_kernel.application.dtos import BaseDto


class SkillStatusDto(BaseDto):
    """Status of one skill stub.

    Attributes:
        name: Skill name (its folder under the skills directory).
        path: The `SKILL.md` that was checked.
        status: `current`, `outdated` or `missing`.
        linked: Whether the skill folder is a symbolic link (installed by `npx skills add`).
        next_steps: The command that installs or refreshes it; empty when current.
    """

    name: str
    path: str
    status: str
    linked: bool = False
    next_steps: tuple[str, ...] = ()
