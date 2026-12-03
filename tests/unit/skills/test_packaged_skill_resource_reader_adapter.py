"""The packaged reader keeps guides and their topic folders apart."""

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
    topics: Path = tmp_path / "noesis"
    topics.mkdir()
    (topics / "vault_import.md").write_text("---\ntitle: T\n---\n", encoding="utf-8")
    (topics / "notes.txt").write_text("ignored", encoding="utf-8")
    (topics / "nested.md").mkdir()
    monkeypatch.setattr(adapter_module, "_guides_folder", lambda: tmp_path)
    return tmp_path


def test_guides_ignore_the_topic_folders(guides_root: Path) -> None:
    assert PackagedSkillResourceReaderAdapter().read_guides() == {"noesis": "# kernel\n"}


def test_topics_are_the_markdown_files_of_the_guide_folder(guides_root: Path) -> None:
    assert PackagedSkillResourceReaderAdapter().read_topics("noesis") == {
        "vault_import": "---\ntitle: T\n---\n"
    }


def test_a_guide_without_a_topic_folder_has_no_topics(guides_root: Path) -> None:
    (guides_root / "plain.md").write_text("# plain\n", encoding="utf-8")

    assert PackagedSkillResourceReaderAdapter().read_topics("plain") == {}
