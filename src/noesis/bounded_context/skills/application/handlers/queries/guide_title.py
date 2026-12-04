"""First heading of a guide or reference, a guide's reference summaries, and reference names."""

from noesis.bounded_context.skills.application.dtos import SkillGuideReferenceDto

REFERENCES_PREFIX: str = "references/"
REFERENCE_SUFFIX: str = ".md"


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


def reference_name(selector: str) -> str:
    """The reference name in a bare `<name>`, also when given as `<name>.md` or `references/<name>.md`."""
    return selector.strip().removeprefix(REFERENCES_PREFIX).removesuffix(REFERENCE_SUFFIX)
