"""Adapter: the agent skills folder on disk."""

import os
from pathlib import Path

from noesis.bounded_context.skills.application.dtos import InstalledSkillDto
from noesis.bounded_context.skills.application.ports import ISkillTargetFilesystem
from noesis.exceptions import SkillPathIsLinkError, SkillWriteFailedError

STUB_FILE: str = "SKILL.md"


class SkillsDirectoryAdapter(ISkillTargetFilesystem):
    """`<skills folder>/<name>/SKILL.md`, refusing symbolic links when it writes.

    Args:
        skills_dir: The skills folder; Claude Code's user skills folder
            (`$CLAUDE_CONFIG_DIR/skills`, else `~/.claude/skills`) when `None`.
    """

    def __init__(self, skills_dir: Path | None = None) -> None:
        self._root: Path = (
            skills_dir.expanduser()
            if skills_dir is not None
            else Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "skills"
        )

    def locate(self, name: str) -> str:
        return str(self._target(name))

    def read(self, name: str) -> str | None:
        target: Path = self._target(name)
        return target.read_text(encoding="utf-8") if target.is_file() else None

    def write(self, name: str, content: str) -> None:
        target: Path = self._target(name)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        except OSError as error:
            raise SkillWriteFailedError(
                f"Cannot write {str(target)!r}: {error}",
                {"path": str(target)},
                next_steps=["Check permissions, or pass `--dir` with a writable folder."],
            ) from error

    def remove(self, name: str) -> bool:
        target: Path = self._target(name)
        if not target.is_file():
            return False
        try:
            target.unlink()
            if not any(target.parent.iterdir()):
                target.parent.rmdir()
        except OSError as error:
            raise SkillWriteFailedError(
                f"Cannot remove {str(target)!r}: {error}",
                {"path": str(target)},
                next_steps=["Check permissions, or remove the file yourself."],
            ) from error
        return True

    def inspect(self, name: str) -> InstalledSkillDto:
        folder: Path = self._root / name
        target: Path = folder / STUB_FILE
        return InstalledSkillDto(
            path=str(target),
            content=target.read_text(encoding="utf-8") if target.is_file() else None,
            linked=folder.is_symlink() or target.is_symlink(),
        )

    def _target(self, name: str) -> Path:
        """`<root>/<name>/SKILL.md`, refusing links: writing through one changes another copy."""
        folder: Path = self._root / name
        target: Path = folder / STUB_FILE
        for path in (folder, target):
            if path.is_symlink():
                raise SkillPathIsLinkError(
                    f"{str(path)!r} is a symbolic link; noesis does not write through it.",
                    {"path": str(path), "link_target": str(path.readlink())},
                    next_steps=[
                        f"Remove the link (`rm {path}`) and run `noesis skills install` again,"
                        " or pass `--dir` with another folder."
                    ],
                )
        return target
