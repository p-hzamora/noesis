"""A packaged guide as the outer layers see it."""

from noesis.shared_kernel.application.dtos import BaseDto


class SkillGuideTopicDto(BaseDto):
    """One topic of a guide, loaded only when its condition applies.

    Attributes:
        name: Topic name (what `skills get <guide> <topic>` takes).
        title: What the topic covers.
        load_when: When an agent should load it.
    """

    name: str
    title: str
    load_when: str


class SkillGuideDto(BaseDto):
    """One packaged guide, or one of its topics.

    Attributes:
        name: Guide name (what `skills get` takes).
        title: First heading of the guide, or the served topic's title.
        content: Kernel Markdown with its Topics table, or the topic's body (empty in listings).
        topic: The topic served; `None` for the kernel and in listings.
        topics: Every topic of the guide, sorted by name.
    """

    name: str
    title: str
    content: str = ""
    topic: str | None = None
    topics: tuple[SkillGuideTopicDto, ...] = ()
