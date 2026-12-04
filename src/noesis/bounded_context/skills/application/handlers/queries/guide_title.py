"""First heading of a guide or reference, a guide's reference summaries, and reference paths."""

from noesis.bounded_context.skills.application.dtos import SkillGuideReferenceDto

REFERENCES_PREFIX: str = "references/"
REFERENCE_SUFFIX: str = ".md"


def guide_title(content: str) -> str:
    """The text of the first Markdown heading, or `""` when there is none."""
    return next(
        (line.lstrip("# ").strip() for line in content.splitlines() if line.startswith("#")), ""
    )


def guide_references(raw: dict[str, str]) -> tuple[SkillGuideReferenceDto, ...]:
    """Path and title of each reference, sorted by name."""
    return tuple(
        SkillGuideReferenceDto(name=reference_path(name), title=guide_title(content))
        for name, content in sorted(raw.items())
    )


def reference_path(name: str) -> str:
    """The path a guide's References table shows for a reference: `references/<name>.md`."""
    return f"{REFERENCES_PREFIX}{name}{REFERENCE_SUFFIX}"


def reference_name(selector: str) -> str:
    """The reference name in `references/<name>.md` or a bare `<name>`."""
    return selector.strip().removeprefix(REFERENCES_PREFIX).removesuffix(REFERENCE_SUFFIX)
