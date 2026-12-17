"""AC6: the auto-approve command page, its ADR, and the pages that point to them exist."""

from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT: Path = Path(__file__).resolve().parents[3]
COMMAND_PAGE: Path = ROOT / "docs/commands/auto-approve.md"
ADR_GLOB: str = "0011-*.md"
REVIEW_GUIDE: Path = ROOT / "skill_guides/noesis/references/review.md"


def test_the_command_page_exists_and_documents_the_flags() -> None:
    """Kind: new"""
    assert COMMAND_PAGE.is_file(), "docs/commands/auto-approve.md is missing"
    text = COMMAND_PAGE.read_text(encoding="utf-8")

    for needle in (
        "noesis review auto-approve",
        "--dry-run",
        "--yes",
        "--project",
        "--limit",
        "--cursor",
    ):
        assert needle in text


def test_the_adr_for_the_auto_approval_policy_exists() -> None:
    """Kind: new"""
    adrs = sorted((ROOT / "docs/adr").glob(ADR_GLOB))
    assert len(adrs) == 1, "expected exactly one docs/adr/0011-*.md"

    text = adrs[0].read_text(encoding="utf-8").lower()

    assert "auto-approv" in text
    assert "alternatives" in text


@pytest.mark.parametrize(
    "page",
    [
        "docs/commands/README.md",
        "docs/cli-cheatsheet.md",
        "skill_guides/noesis/references/review.md",
    ],
)
def test_the_command_is_listed_in_the_indexes_and_the_skill_guide(page: str) -> None:
    """Kind: new"""
    assert "auto-approve" in (ROOT / page).read_text(encoding="utf-8")
