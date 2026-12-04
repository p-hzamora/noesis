"""`skills get <guide> [--reference <name>]` over the real packaged guides, and their integrity."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from noesis.interfaces.cli import run

pytestmark = pytest.mark.integration

GUIDES: Path = Path(__file__).resolve().parents[3] / "skill_guides"
KERNEL: Path = GUIDES / "noesis.md"
REFERENCES: Path = GUIDES / "noesis" / "references"
KERNEL_MAX_LINES: int = 140
REFERENCES_HEADING: str = "\n## References\n"
TABLE_ROW: re.Pattern[str] = re.compile(r"^\|.*\| `([a-z0-9_-]+)` \|$", re.MULTILINE)
POINTER: re.Pattern[str] = re.compile(
    r"noesis\s+skills\s+get\s+noesis\s+--reference\s+([a-z0-9_-]+)`"
)
ANY_GET: re.Pattern[str] = re.compile(r"noesis\s+skills\s+get\s+noesis\b(?!`)")
PLACEHOLDER_POINTER: str = "noesis skills get noesis --reference <name>`"


def _result(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    envelope: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert envelope["ok"] is True
    result: dict[str, Any] = envelope["result"]
    return result


def _reference_names() -> list[str]:
    names: list[str] = sorted(path.stem for path in REFERENCES.glob("*.md"))
    assert names, "skill_guides/noesis/references/ ships no reference"
    return names


def _kernel() -> str:
    return KERNEL.read_text(encoding="utf-8")


def _pages() -> dict[str, str]:
    pages: dict[str, str] = {"noesis.md": _kernel()}
    for path in REFERENCES.glob("*.md"):
        pages[f"references/{path.name}"] = path.read_text(encoding="utf-8")
    return pages


def test_the_kernel_is_served_as_written_with_its_references(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(["skills", "get", "noesis", "--json"]) == 0
    guide = _result(capsys)

    assert guide["reference"] is None
    assert guide["content"] == _kernel()
    assert [reference["name"] for reference in guide["references"]] == _reference_names()


def test_each_reference_is_served_by_name_with_its_heading_as_title(
    capsys: pytest.CaptureFixture[str],
) -> None:
    for name in _reference_names():
        assert run(["skills", "get", "noesis", "--reference", name, "--json"]) == 0
        reference = _result(capsys)
        content: str = (REFERENCES / f"{name}.md").read_text(encoding="utf-8")
        assert reference["reference"] == name
        assert reference["content"] == content
        assert content.startswith(f"# {reference['title']}\n"), name


@pytest.mark.parametrize("selector", ["capture.md", "references/capture.md"])
def test_a_file_path_selects_the_same_reference(
    selector: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["skills", "get", "noesis", "--reference", selector, "--json"]) == 0

    assert _result(capsys)["reference"] == "capture"


def test_the_listing_carries_the_references(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["skills", "list", "--json"]) == 0
    noesis = next(guide for guide in _result(capsys)["guides"] if guide["name"] == "noesis")

    assert [reference["name"] for reference in noesis["references"]] == _reference_names()
    assert all(reference["title"] for reference in noesis["references"])


def test_an_unknown_reference_lists_the_available_names(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(["skills", "get", "noesis", "--reference", "nope", "--json"]) == 2
    error = json.loads(capsys.readouterr().out)["error"]

    assert error["code"] == "INTEGRATION_001_SKILL_GUIDE_NOT_FOUND"
    assert error["metadata"]["available"] == _reference_names()
    assert error["next_steps"] == ["Run `noesis skills get noesis` and read its References table."]


@pytest.mark.parametrize("value", ["", "   "])
def test_an_empty_reference_is_a_usage_error(
    value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["skills", "get", "noesis", "--reference", value, "--json"]) == 2
    assert "--reference" in capsys.readouterr().err


def test_a_reference_is_not_a_positional_argument(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["skills", "get", "noesis", "capture", "--json"]) == 2
    capsys.readouterr()


def test_the_references_table_lists_exactly_the_reference_files() -> None:
    _, heading, table = _kernel().partition(REFERENCES_HEADING)
    assert heading, "the kernel has no References section"
    rows: list[str] = TABLE_ROW.findall(table)

    assert len(rows) == len(set(rows)), "a reference is listed twice"
    assert set(rows) == set(_reference_names())


def test_every_reference_pointer_resolves() -> None:
    named: set[str] = {name for page in _pages().values() for name in POINTER.findall(page)}

    assert named, "the guide points to no reference"
    assert named <= set(_reference_names())


def test_every_pointer_uses_the_reference_option_with_a_bare_name() -> None:
    for page_name, page in _pages().items():
        for match in ANY_GET.finditer(page):
            pointer: str = page[match.start() :][:80]
            assert POINTER.match(page, match.start()) or pointer.startswith(PLACEHOLDER_POINTER), (
                f"{page_name}: {pointer}"
            )


def test_the_kernel_stays_short() -> None:
    assert len(_kernel().splitlines()) <= KERNEL_MAX_LINES
