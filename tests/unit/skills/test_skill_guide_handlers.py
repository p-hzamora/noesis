"""`skills get` and `skills list` over a fake resource reader: kernel, topics, errors."""

import pytest

from noesis.bounded_context.skills.application.dtos import SkillGuideDto, SkillGuideTopicDto
from noesis.bounded_context.skills.application.handlers import (
    GetSkillGuideHandler,
    GetSkillGuideQuery,
    ListSkillGuidesHandler,
    ListSkillGuidesQuery,
)
from noesis.bounded_context.skills.application.ports import ISkillResourceReader
from noesis.exceptions import SkillGuideNotFoundError, SkillGuideTopicInvalidError

pytestmark = pytest.mark.unit

KERNEL: str = "# noesis: guide\n\nAlways read this.\n"
IMPORT_TOPIC: str = (
    "---\n"
    "title: Import a vault or a file\n"
    "load_when: Running `noesis import` or fixing imported vault links\n"
    "---\n"
    "\n"
    "# Import\n\nRun it.\n"
)
ERRORS_TOPIC: str = (
    '---\ntitle: "Error codes"\nload_when: A command fails with a code: read it\n---\n# Errors\n'
)


class FakeResources(ISkillResourceReader):
    def __init__(
        self, guides: dict[str, str], topics: dict[str, dict[str, str]] | None = None
    ) -> None:
        self._guides: dict[str, str] = guides
        self._topics: dict[str, dict[str, str]] = topics or {}

    def read_guides(self) -> dict[str, str]:
        return dict(self._guides)

    def read_topics(self, guide: str) -> dict[str, str]:
        return dict(self._topics.get(guide, {}))

    def read_stubs(self) -> dict[str, str]:
        return {}


def _resources(**topics: str) -> FakeResources:
    return FakeResources({"noesis": KERNEL}, {"noesis": dict(topics)})


async def _get(resources: ISkillResourceReader, topic: str | None = None) -> SkillGuideDto:
    return await GetSkillGuideHandler(resources=resources).handle(
        GetSkillGuideQuery(name="noesis", topic=topic)
    )


async def test_the_kernel_ends_with_a_topics_table_sorted_by_name() -> None:
    guide = await _get(_resources(vault_import=IMPORT_TOPIC, errors=ERRORS_TOPIC))

    assert guide.topic is None
    assert guide.title == "noesis: guide"
    assert guide.content == (
        "# noesis: guide\n\nAlways read this.\n"
        "\n"
        "## Topics\n"
        "\n"
        "Load a topic only when its condition applies: `noesis skills get noesis <topic>`.\n"
        "\n"
        "| Load when | Topic |\n"
        "|---|---|\n"
        "| A command fails with a code: read it | `errors` |\n"
        "| Running `noesis import` or fixing imported vault links | `vault_import` |\n"
    )
    assert [topic.name for topic in guide.topics] == ["errors", "vault_import"]


async def test_a_guide_without_topics_is_served_unchanged() -> None:
    guide = await _get(_resources())

    assert guide.content == KERNEL
    assert guide.topics == ()


async def test_a_topic_is_served_without_its_frontmatter() -> None:
    guide = await _get(_resources(vault_import=IMPORT_TOPIC), topic="vault_import")

    assert guide.topic == "vault_import"
    assert guide.title == "Import a vault or a file"
    assert guide.content == "# Import\n\nRun it.\n"
    assert "load_when" not in guide.content


async def test_an_unknown_topic_names_the_available_ones() -> None:
    with pytest.raises(SkillGuideNotFoundError) as caught:
        await _get(_resources(vault_import=IMPORT_TOPIC, errors=ERRORS_TOPIC), topic="nope")

    assert caught.value.metadata == {"available": ["errors", "vault_import"]}
    assert caught.value.next_steps == ("Run `noesis skills get noesis` and read its Topics table.",)


async def test_an_unknown_guide_is_still_not_found() -> None:
    with pytest.raises(SkillGuideNotFoundError) as caught:
        await GetSkillGuideHandler(resources=_resources()).handle(
            GetSkillGuideQuery(name="other", topic="x")
        )

    assert caught.value.metadata == {"available": ["noesis"]}


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param("# No frontmatter\n", id="missing"),
        pytest.param("---\ntitle: T\nload_when: W\n", id="unclosed"),
        pytest.param("---\ntitle: T\n---\nBody\n", id="no-load-when"),
        pytest.param("---\ntitle:\nload_when: W\n---\nBody\n", id="empty-title"),
    ],
)
async def test_invalid_frontmatter_is_a_clear_error(raw: str) -> None:
    with pytest.raises(SkillGuideTopicInvalidError) as caught:
        await _get(_resources(broken=raw))

    assert caught.value.error_code == "INTEGRATION_002_SKILL_GUIDE_TOPIC_INVALID"
    assert caught.value.metadata["topic"] == "broken"


async def test_the_listing_carries_each_guides_topics() -> None:
    resources = FakeResources(
        {"noesis": KERNEL, "other": "# Other\n"}, {"noesis": {"vault_import": IMPORT_TOPIC}}
    )

    guides = await ListSkillGuidesHandler(resources=resources).handle(ListSkillGuidesQuery())

    assert [(guide.name, guide.content) for guide in guides] == [("noesis", ""), ("other", "")]
    assert guides[0].topics == (
        SkillGuideTopicDto(
            name="vault_import",
            title="Import a vault or a file",
            load_when="Running `noesis import` or fixing imported vault links",
        ),
    )
    assert guides[1].topics == ()
