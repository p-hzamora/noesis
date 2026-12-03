"""Read one packaged guide, or one of its topics (`skills get`)."""

from collections.abc import Iterable

from noesis.bounded_context.skills.application.dtos import SkillGuideDto, SkillGuideTopicDto
from noesis.bounded_context.skills.application.ports import ISkillResourceReader
from noesis.exceptions import SkillGuideNotFoundError
from noesis.shared_kernel.application.handlers import IHandler
from noesis.shared_kernel.domain import JsonValue
from noesis.utils import FrozenObject

from .guide_title import guide_title
from .guide_topic import GuideTopic, read_guide_topics

TOPICS_HEADER: str = (
    "## Topics\n"
    "\n"
    "Load a topic only when its condition applies: `noesis skills get {guide} <topic>`.\n"
    "\n"
    "| Load when | Topic |\n"
    "|---|---|\n"
)


class GetSkillGuideQuery(FrozenObject):
    """Ask for one guide, or one of its topics.

    Attributes:
        name: Guide name, e.g. `noesis`.
        topic: Topic name; `None` serves the kernel with its Topics table.
    """

    name: str
    topic: str | None = None


class GetSkillGuideHandler(IHandler[GetSkillGuideQuery, SkillGuideDto]):
    """Returns a guide's kernel, or one topic's body, with the guide's topics."""

    def __init__(self, *, resources: ISkillResourceReader) -> None:
        self._resources: ISkillResourceReader = resources

    async def handle(self, action: GetSkillGuideQuery) -> SkillGuideDto:
        """Read a guide or one of its topics.

        Raises:
            SkillGuideNotFoundError: This version ships no guide, or no topic, of that name.
            SkillGuideTopicInvalidError: A topic file of the guide has invalid frontmatter.
        """
        guides: dict[str, str] = self._resources.read_guides()
        if action.name not in guides:
            raise SkillGuideNotFoundError(
                f"No guide named {action.name!r}.",
                {"available": _names(guides)},
                next_steps=["Run `noesis skills list`."],
            )
        topics: tuple[GuideTopic, ...] = read_guide_topics(self._resources, action.name)
        summaries: tuple[SkillGuideTopicDto, ...] = tuple(
            SkillGuideTopicDto.model_validate(topic) for topic in topics
        )
        if action.topic is None:
            kernel: str = guides[action.name]
            return SkillGuideDto(
                name=action.name,
                title=guide_title(kernel),
                content=_with_topics_table(action.name, kernel, topics),
                topics=summaries,
            )
        served: GuideTopic | None = next((t for t in topics if t.name == action.topic), None)
        if served is None:
            raise SkillGuideNotFoundError(
                f"Guide {action.name!r} has no topic named {action.topic!r}.",
                {"available": _names(topic.name for topic in topics)},
                next_steps=[f"Run `noesis skills get {action.name}` and read its Topics table."],
            )
        return SkillGuideDto(
            name=action.name,
            title=served.title,
            content=served.body,
            topic=served.name,
            topics=summaries,
        )


def _names(names: Iterable[str]) -> list[JsonValue]:
    available: list[JsonValue] = []
    available.extend(sorted(names))  # list[str] is not a list[JsonValue]; extend is covariant
    return available


def _with_topics_table(guide: str, kernel: str, topics: tuple[GuideTopic, ...]) -> str:
    """The kernel with a generated `## Topics` section appended, or as is when there are none."""
    if not topics:
        return kernel
    rows: str = "".join(
        f"| {topic.load_when.replace('|', r'\|')} | `{topic.name}` |\n" for topic in topics
    )
    return f"{kernel.rstrip()}\n\n{TOPICS_HEADER.format(guide=guide)}{rows}"
