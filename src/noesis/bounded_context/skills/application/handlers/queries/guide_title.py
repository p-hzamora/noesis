"""First heading of a guide or reference, and a guide's reference summaries."""

from noesis.bounded_context.skills.application.dtos import SkillGuideReferenceDto


def guide_title(content: str) -> str:
    """The text of the first Markdown heading, or `""` when there is none."""
    return next(
        (line.lstrip("# ").strip() for line in content.splitlines() if line.startswith("#")), ""
    )


def guide_references(raw: dict[str, str]) -> tuple[SkillGuideReferenceDto, ...]:
    """Name and title of each reference, sorted by name."""
    return tuple(
        SkillGuideReferenceDto(name=name, title=guide_title(content))
        for name, content in sorted(raw.items())
    )
