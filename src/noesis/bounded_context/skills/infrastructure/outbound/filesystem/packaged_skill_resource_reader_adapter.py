"""Adapter: guides and stubs packaged with noesis."""

from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

from noesis.bounded_context.skills.application.ports import ISkillResourceReader

GUIDES_FOLDER: str = "skill_guides"
GUIDES_ROOT: Path = (
    Path(__file__).resolve().parents[7] / GUIDES_FOLDER
)  # filesystem/outbound/infrastructure/skills/bounded_context/noesis/src/<root>
GUIDE_SUFFIX: str = ".md"
REFERENCES_FOLDER: str = "references"  # skill_guides/<guide>/references/<name>.md
STUBS_FOLDER: str = "skills"
STUBS_ROOT: Path = GUIDES_ROOT.parent / STUBS_FOLDER
STUB_FILE: str = "SKILL.md"


class PackagedSkillResourceReaderAdapter(ISkillResourceReader):
    """Reads from the installed package (hatch `force-include`), else from the source tree."""

    def read_guides(self) -> dict[str, str]:
        return _read_markdown(_guides_folder())

    def read_references(self, guide: str) -> dict[str, str]:
        folder: Traversable | Path = _guides_folder().joinpath(guide, REFERENCES_FOLDER)
        return _read_markdown(folder) if folder.is_dir() else {}

    def read_stubs(self) -> dict[str, str]:
        packaged: Traversable = files("noesis").joinpath(STUBS_FOLDER)
        folder: Traversable | Path = packaged if packaged.is_dir() else STUBS_ROOT
        return {
            item.name: item.joinpath(STUB_FILE).read_text(encoding="utf-8")
            for item in folder.iterdir()
            if item.is_dir() and item.joinpath(STUB_FILE).is_file()
        }


def _guides_folder() -> Traversable | Path:
    packaged: Traversable = files("noesis").joinpath(GUIDES_FOLDER)
    return packaged if packaged.is_dir() else GUIDES_ROOT


def _read_markdown(folder: Traversable | Path) -> dict[str, str]:
    """Markdown files of one folder by stem; subfolders (a guide's references) are skipped."""
    return {
        item.name.removesuffix(GUIDE_SUFFIX): item.read_text(encoding="utf-8")
        for item in folder.iterdir()
        if item.is_file() and item.name.endswith(GUIDE_SUFFIX)
    }
