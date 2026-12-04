"""The packaged reader keeps guides and their reference folders apart."""

from pathlib import Path

import pytest

from noesis.bounded_context.skills.infrastructure.outbound.filesystem import (
    PackagedSkillResourceReaderAdapter,
)
from noesis.bounded_context.skills.infrastructure.outbound.filesystem import (
    packaged_skill_resource_reader_adapter as adapter_module,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def guides_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "noesis.md").write_text("# kernel\n", encoding="utf-8")
    references: Path = tmp_path / "noesis" / "references"
    references.mkdir(parents=True)
    (references / "vault_import.md").write_text("# Import\n", encoding="utf-8")
    (references / "notes.txt").write_text("ignored", encoding="utf-8")
    (references / "nested.md").mkdir()
    (tmp_path / "noesis" / "stray.md").write_text("# not a reference\n", encoding="utf-8")
    monkeypatch.setattr(adapter_module, "_guides_folder", lambda: tmp_path)
    return tmp_path


def test_guides_ignore_the_reference_folders(guides_root: Path) -> None:
    assert PackagedSkillResourceReaderAdapter().read_guides() == {"noesis": "# kernel\n"}


def test_references_are_the_markdown_files_of_the_references_folder(guides_root: Path) -> None:
    assert PackagedSkillResourceReaderAdapter().read_references("noesis") == {
        "vault_import": "# Import\n"
    }


def test_a_guide_without_a_references_folder_has_no_references(guides_root: Path) -> None:
    (guides_root / "plain.md").write_text("# plain\n", encoding="utf-8")

    assert PackagedSkillResourceReaderAdapter().read_references("plain") == {}
