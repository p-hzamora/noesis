"""`skills get` and `skills list` over a fake resource reader: kernel, references, errors."""

import pytest

from noesis.bounded_context.skills.application.dtos import SkillGuideDto, SkillGuideReferenceDto
from noesis.bounded_context.skills.application.handlers import (
    GetSkillGuideHandler,
    GetSkillGuideQuery,
    ListSkillGuidesHandler,
    ListSkillGuidesQuery,
)
from noesis.bounded_context.skills.application.ports import ISkillResourceReader
from noesis.exceptions import SkillGuideNotFoundError

pytestmark = pytest.mark.unit

KERNEL: str = "# noesis: guide\n\nAlways read this.\n\n## References\n\n| Load when | Reference |\n"
IMPORT_REFERENCE: str = "# Import a vault or a file\n\nRun it.\n"
ERRORS_REFERENCE: str = "Intro before the heading.\n\n## Error codes\n"


class FakeResources(ISkillResourceReader):
    def __init__(
        self, guides: dict[str, str], references: dict[str, dict[str, str]] | None = None
    ) -> None:
        self._guides: dict[str, str] = guides
        self._references: dict[str, dict[str, str]] = references or {}

    def read_guides(self) -> dict[str, str]:
        return dict(self._guides)

    def read_references(self, guide: str) -> dict[str, str]:
        return dict(self._references.get(guide, {}))

    def read_stubs(self) -> dict[str, str]:
        return {}


def _resources(**references: str) -> FakeResources:
    return FakeResources({"noesis": KERNEL}, {"noesis": dict(references)})


async def _get(resources: ISkillResourceReader, reference: str | None = None) -> SkillGuideDto:
    return await GetSkillGuideHandler(resources=resources).handle(
        GetSkillGuideQuery(name="noesis", reference=reference)
    )


async def test_the_kernel_is_served_as_written_with_its_references_by_name() -> None:
    guide = await _get(_resources(vault_import=IMPORT_REFERENCE, errors=ERRORS_REFERENCE))

    assert guide.reference is None
    assert guide.title == "noesis: guide"
    assert guide.content == KERNEL
    assert guide.references == (
        SkillGuideReferenceDto(name="references/errors.md", title="Error codes"),
        SkillGuideReferenceDto(name="references/vault_import.md", title="Import a vault or a file"),
    )


async def test_a_guide_without_references_has_none() -> None:
    guide = await _get(_resources())

    assert guide.content == KERNEL
    assert guide.references == ()


@pytest.mark.parametrize(
    "selector", ["references/vault_import.md", "vault_import", " references/vault_import.md "]
)
async def test_a_reference_is_served_whole_with_its_first_heading_as_title(
    selector: str,
) -> None:
    guide = await _get(_resources(vault_import=IMPORT_REFERENCE), reference=selector)

    assert guide.reference == "references/vault_import.md"
    assert guide.title == "Import a vault or a file"
    assert guide.content == IMPORT_REFERENCE


async def test_an_unknown_reference_names_the_available_ones() -> None:
    with pytest.raises(SkillGuideNotFoundError) as caught:
        await _get(
            _resources(vault_import=IMPORT_REFERENCE, errors=ERRORS_REFERENCE), reference="nope"
        )

    assert caught.value.metadata == {
        "available": ["references/errors.md", "references/vault_import.md"]
    }
    assert caught.value.next_steps == (
        "Run `noesis skills get noesis` and read its References table.",
    )


async def test_an_unknown_guide_is_still_not_found() -> None:
    with pytest.raises(SkillGuideNotFoundError) as caught:
        await GetSkillGuideHandler(resources=_resources()).handle(
            GetSkillGuideQuery(name="other", reference="x")
        )

    assert caught.value.metadata == {"available": ["noesis"]}


async def test_the_listing_carries_each_guides_references() -> None:
    resources = FakeResources(
        {"noesis": KERNEL, "other": "# Other\n"}, {"noesis": {"vault_import": IMPORT_REFERENCE}}
    )

    guides = await ListSkillGuidesHandler(resources=resources).handle(ListSkillGuidesQuery())

    assert [(guide.name, guide.content) for guide in guides] == [("noesis", ""), ("other", "")]
    assert guides[0].references == (
        SkillGuideReferenceDto(name="references/vault_import.md", title="Import a vault or a file"),
    )
    assert guides[1].references == ()
