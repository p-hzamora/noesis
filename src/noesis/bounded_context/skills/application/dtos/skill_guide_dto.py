"""A packaged guide as the outer layers see it."""

from noesis.shared_kernel.application.dtos import BaseDto


class SkillGuideDto(BaseDto):
    """One packaged guide.

    Attributes:
        name: Guide name (what `skills get` takes).
        title: First heading of the guide.
        content: Full Markdown (empty in listings).
    """

    name: str
    title: str
    content: str = ""
