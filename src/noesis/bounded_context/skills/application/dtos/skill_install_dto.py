"""What happened to one skill stub."""

from noesis.shared_kernel.application.dtos import BaseDto


class SkillInstallDto(BaseDto):
    """Outcome for one skill stub.

    Attributes:
        name: Skill name (its folder under the skills directory).
        path: The `SKILL.md` written or removed.
        status: `created`, `updated` or `unchanged` (install); `removed` or `absent` (uninstall).
    """

    name: str
    path: str
    status: str
