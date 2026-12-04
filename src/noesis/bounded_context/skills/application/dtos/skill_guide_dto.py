"""A packaged guide as the outer layers see it."""

from noesis.shared_kernel.application.dtos import BaseDto


class SkillGuideReferenceDto(BaseDto):
    """One reference of a guide, loaded only when its condition in the guide applies.

    Attributes:
        name: Reference path, `references/<name>.md` (what `skills get <guide> --reference` takes).
        title: First heading of the reference.
    """

    name: str
    title: str


class SkillGuideDto(BaseDto):
    """One packaged guide, or one of its references.

    Attributes:
        name: Guide name (what `skills get` takes).
        title: First heading of the guide, or of the served reference.
        content: Kernel Markdown, or the reference's Markdown (empty in listings).
        reference: The reference served, as `references/<name>.md`; `None` for the kernel and in
            listings.
        references: Every reference of the guide, sorted by name.
    """

    name: str
    title: str
    content: str = ""
    reference: str | None = None
    references: tuple[SkillGuideReferenceDto, ...] = ()
