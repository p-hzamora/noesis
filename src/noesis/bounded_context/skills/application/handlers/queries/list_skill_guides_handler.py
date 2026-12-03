"""List the packaged guides (`skills list`)."""

from noesis.bounded_context.skills.application.dtos import SkillGuideDto
from noesis.bounded_context.skills.application.ports import ISkillResourceReader
from noesis.shared_kernel.application.handlers import IHandler
from noesis.utils import FrozenObject

from .guide_title import guide_title


class ListSkillGuidesQuery(FrozenObject):
    """Ask for every guide this version ships."""


class ListSkillGuidesHandler(IHandler[ListSkillGuidesQuery, tuple[SkillGuideDto, ...]]):
    """Lists the guides by name, without their content."""

    def __init__(self, *, resources: ISkillResourceReader) -> None:
        self._resources: ISkillResourceReader = resources

    async def handle(self, action: ListSkillGuidesQuery) -> tuple[SkillGuideDto, ...]:
        """Name and title of each guide, sorted by name."""
        return tuple(
            SkillGuideDto(name=name, title=guide_title(content))
            for name, content in sorted(self._resources.read_guides().items())
        )
