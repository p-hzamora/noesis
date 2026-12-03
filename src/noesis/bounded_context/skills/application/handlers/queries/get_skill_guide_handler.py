"""Read one packaged guide (`skills get`)."""

from noesis.bounded_context.skills.application.dtos import SkillGuideDto
from noesis.bounded_context.skills.application.ports import ISkillResourceReader
from noesis.exceptions import SkillGuideNotFoundError
from noesis.shared_kernel.application.handlers import IHandler
from noesis.shared_kernel.domain import JsonValue
from noesis.utils import FrozenObject

from .guide_title import guide_title


class GetSkillGuideQuery(FrozenObject):
    """Ask for one guide.

    Attributes:
        name: Guide name, e.g. `noesis`.
    """

    name: str


class GetSkillGuideHandler(IHandler[GetSkillGuideQuery, SkillGuideDto]):
    """Returns a guide with its content."""

    def __init__(self, *, resources: ISkillResourceReader) -> None:
        self._resources: ISkillResourceReader = resources

    async def handle(self, action: GetSkillGuideQuery) -> SkillGuideDto:
        """Read a guide.

        Raises:
            SkillGuideNotFoundError: This version ships no guide of that name.
        """
        guides: dict[str, str] = self._resources.read_guides()
        if action.name not in guides:
            available: list[JsonValue] = []
            available.extend(
                sorted(guides)
            )  # list[str] is not a list[JsonValue]; extend is covariant
            raise SkillGuideNotFoundError(
                f"No guide named {action.name!r}.",
                {"available": available},
                next_steps=["Run `noesis skills list`."],
            )
        content: str = guides[action.name]
        return SkillGuideDto(name=action.name, title=guide_title(content), content=content)
