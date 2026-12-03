"""A guide topic: a section an agent loads only when its condition applies."""

from noesis.bounded_context.skills.application.ports import ISkillResourceReader
from noesis.exceptions import SkillGuideTopicInvalidError
from noesis.utils import FrozenObject

FENCE: str = "---"
REQUIRED_KEYS: tuple[str, ...] = ("title", "load_when")


class GuideTopic(FrozenObject):
    """One parsed topic file.

    Attributes:
        name: Topic name (its file name without `.md`).
        title: What the topic covers.
        load_when: The condition under which an agent loads it.
        body: The Markdown after the frontmatter.
    """

    name: str
    title: str
    load_when: str
    body: str


def parse_topic(guide: str, name: str, raw: str) -> GuideTopic:
    """Split a topic file into its `title`/`load_when` frontmatter and its body.

    Raises:
        SkillGuideTopicInvalidError: The frontmatter is missing, unclosed, or lacks a key.
    """
    lines: list[str] = raw.splitlines()
    end: int | None = None
    if lines and lines[0].strip() == FENCE:
        end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == FENCE), None)
    if end is None:
        raise _invalid(guide, name, "it does not start with `---` frontmatter closed by `---`")
    fields: dict[str, str] = {}
    for line in lines[1:end]:
        key, separator, value = line.partition(":")
        if separator:
            fields[key.strip()] = _unquote(value.strip())
    missing: list[str] = [key for key in REQUIRED_KEYS if not fields.get(key)]
    if missing:
        raise _invalid(guide, name, f"its frontmatter lacks {', '.join(missing)}")
    return GuideTopic(
        name=name,
        title=fields["title"],
        load_when=fields["load_when"],
        body="\n".join(lines[end + 1 :]).lstrip("\n") + ("\n" if raw.endswith("\n") else ""),
    )


def read_guide_topics(resources: ISkillResourceReader, guide: str) -> tuple[GuideTopic, ...]:
    """Every topic of a guide, parsed and sorted by name.

    Raises:
        SkillGuideTopicInvalidError: A topic file has invalid frontmatter.
    """
    return tuple(
        parse_topic(guide, name, raw) for name, raw in sorted(resources.read_topics(guide).items())
    )


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1].strip()
    return value


def _invalid(guide: str, name: str, reason: str) -> SkillGuideTopicInvalidError:
    return SkillGuideTopicInvalidError(
        f"Topic {name!r} of guide {guide!r} is invalid: {reason}.",
        {"guide": guide, "topic": name, "required": [*REQUIRED_KEYS]},
        next_steps=[
            f"Start skill_guides/{guide}/{name}.md with `---`, `title: ...`, "
            "`load_when: ...`, `---`."
        ],
    )
