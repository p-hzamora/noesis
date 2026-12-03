"""List the packaged guides (`skills list`)."""

from noesis.bounded_context.skills.application.dtos import SkillGuideDto, SkillGuideTopicDto
from noesis.bounded_context.skills.application.ports import ISkillResourceReader
from noesis.shared_kernel.application.handlers import IHandler
from noesis.utils import FrozenObject

from .guide_title import guide_title
from .guide_topic import read_guide_topics


class ListSkillGuidesQuery(FrozenObject):
    """Ask for every guide this version ships."""


class ListSkillGuidesHandler(IHandler[ListSkillGuidesQuery, tuple[SkillGuideDto, ...]]):
    """Lists the guides by name with their topics, without their content."""

    def __init__(self, *, resources: ISkillResourceReader) -> None:
        self._resources: ISkillResourceReader = resources

    async def handle(self, action: ListSkillGuidesQuery) -> tuple[SkillGuideDto, ...]:
        """Name, title and topics of each guide, sorted by name.

        Raises:
            SkillGuideTopicInvalidError: A topic file has invalid frontmatter.
        """
        return tuple(
            SkillGuideDto(
                name=name,
                title=guide_title(content),
                topics=tuple(
                    SkillGuideTopicDto.model_validate(topic)
                    for topic in read_guide_topics(self._resources, name)
                ),
            )
            for name, content in sorted(self._resources.read_guides().items())
        )
