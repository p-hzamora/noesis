"""`noesis skills`: version-matched guides that installed agent skills load at run time."""

import os
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Annotated

import typer

from noesis.exceptions import (
    SkillGuideNotFoundError,
    SkillPathIsLinkError,
    SkillWriteFailedError,
)
from noesis.interfaces.cli import output
from noesis.interfaces.cli.options import JsonOption
from noesis.interfaces.cli.responses import (
    SkillGuideListResponse,
    SkillGuideResponse,
    SkillInstallListResponse,
    SkillInstallResponse,
    SkillStatusListResponse,
    SkillStatusResponse,
)
from noesis.shared_kernel.domain import (
    JsonValue,
)

GUIDES_FOLDER: str = "skill_guides"
GUIDES_ROOT: Path = (
    Path(__file__).resolve().parents[5] / GUIDES_FOLDER
)  # commands/cli/interfaces/noesis/src/<root>
GUIDE_SUFFIX: str = ".md"
STUBS_FOLDER: str = "skills"
STUBS_ROOT: Path = GUIDES_ROOT.parent / STUBS_FOLDER
STUB_FILE: str = "SKILL.md"

SkillsDirOption = Annotated[
    Path | None,
    typer.Option(
        "--dir",
        file_okay=False,
        help="Agent skills folder (default: $CLAUDE_CONFIG_DIR/skills or ~/.claude/skills).",
    ),
]

skills_app: typer.Typer = typer.Typer(
    help="Agent skill: install the stub, and serve the guide it loads (`noesis skills get noesis`).",
    no_args_is_help=True,
)


def _guides() -> dict[str, Traversable]:
    """The guides of the installed package (hatch `force-include`), else those of the source tree."""
    packaged: Traversable = files("noesis").joinpath(GUIDES_FOLDER)
    folder: Traversable | Path = packaged if packaged.is_dir() else GUIDES_ROOT
    return {
        item.name.removesuffix(GUIDE_SUFFIX): item
        for item in folder.iterdir()
        if item.name.endswith(GUIDE_SUFFIX)
    }


def _title(content: str) -> str:
    return next(
        (line.lstrip("# ").strip() for line in content.splitlines() if line.startswith("#")), ""
    )


@skills_app.command("list")
def list_guides(as_json: JsonOption = False) -> None:
    """List the guides this noesis version ships."""
    guides: tuple[SkillGuideResponse, ...] = tuple(
        SkillGuideResponse(name=name, title=_title(item.read_text(encoding="utf-8")))
        for name, item in sorted(_guides().items())
    )
    output.emit(SkillGuideListResponse(guides=guides))


@skills_app.command("get")
def get_guide(
    name: Annotated[str, typer.Argument(help="Guide name, e.g. `noesis`.")],
    as_json: JsonOption = False,
) -> None:
    """Print a guide (what an agent reads before using noesis)."""
    guides: dict[str, Traversable] = _guides()
    if name not in guides:
        available: list[JsonValue] = []
        available.extend(sorted(guides))  # list[str] is not a list[JsonValue]; extend is covariant
        raise SkillGuideNotFoundError(
            f"No guide named {name!r}.",
            {"available": available},
            next_steps=["Run `noesis skills list`."],
        )
    content: str = guides[name].read_text(encoding="utf-8")
    output.emit(SkillGuideResponse(name=name, title=_title(content), content=content))


def _stubs() -> dict[str, Traversable]:
    """The skill stubs (`skills/<name>/SKILL.md`) of the installed package, else of the source tree."""
    packaged: Traversable = files("noesis").joinpath(STUBS_FOLDER)
    folder: Traversable | Path = packaged if packaged.is_dir() else STUBS_ROOT
    return {
        item.name: item.joinpath(STUB_FILE)
        for item in folder.iterdir()
        if item.is_dir() and item.joinpath(STUB_FILE).is_file()
    }


def _skills_dir(given: Path | None) -> Path:
    """`--dir`, else Claude Code's user skills folder."""
    if given is not None:
        return given.expanduser()
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "skills"


def _target(skills_dir: Path, name: str) -> Path:
    """`<skills_dir>/<name>/SKILL.md`, refusing links: writing through one changes another copy."""
    folder: Path = skills_dir / name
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


@skills_app.command("install")
def install_skills(skills_dir: SkillsDirOption = None, as_json: JsonOption = False) -> None:
    """Install or refresh the agent skill stub (safe to re-run; run again after upgrading)."""
    root: Path = _skills_dir(skills_dir)
    results: list[SkillInstallResponse] = []
    for name, stub in sorted(_stubs().items()):
        target: Path = _target(root, name)
        content: str = stub.read_text(encoding="utf-8")
        previous: str | None = target.read_text(encoding="utf-8") if target.is_file() else None
        status: str = (
            "created" if previous is None else "unchanged" if previous == content else "updated"
        )
        if status != "unchanged":
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            except OSError as error:
                raise SkillWriteFailedError(
                    f"Cannot write {str(target)!r}: {error}",
                    {"path": str(target)},
                    next_steps=["Check permissions, or pass `--dir` with a writable folder."],
                ) from error
        results.append(SkillInstallResponse(name=name, path=str(target), status=status))
    output.emit(SkillInstallListResponse(skills=tuple(results)))


@skills_app.command("status")
def skills_status(skills_dir: SkillsDirOption = None, as_json: JsonOption = False) -> None:
    """Check whether the installed skill stub matches this version (read-only; follows links)."""
    root: Path = _skills_dir(skills_dir)
    results: list[SkillStatusResponse] = []
    for name, stub in sorted(_stubs().items()):
        folder: Path = root / name
        target: Path = folder / STUB_FILE
        linked: bool = folder.is_symlink() or target.is_symlink()
        status: str = (
            "missing"
            if not target.is_file()
            else "current"
            if target.read_text(encoding="utf-8") == stub.read_text(encoding="utf-8")
            else "outdated"
        )
        next_steps: tuple[str, ...] = ()
        if status == "missing":
            next_steps = (
                "noesis skills install",
                f"npx skills add p-hzamora/noesis --skill {name} -g",
            )
        elif status == "outdated":
            next_steps = (
                (f"npx skills update {name} -g -y",) if linked else ("noesis skills install",)
            )
        results.append(
            SkillStatusResponse(
                name=name, path=str(target), status=status, linked=linked, next_steps=next_steps
            )
        )
    output.emit(SkillStatusListResponse(skills=tuple(results)))


@skills_app.command("uninstall")
def uninstall_skills(skills_dir: SkillsDirOption = None, as_json: JsonOption = False) -> None:
    """Remove the agent skill stub that `skills install` wrote (safe to re-run)."""
    root: Path = _skills_dir(skills_dir)
    results: list[SkillInstallResponse] = []
    for name in sorted(_stubs()):
        target: Path = _target(root, name)
        status: str = "absent"
        if target.is_file():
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
            status = "removed"
        results.append(SkillInstallResponse(name=name, path=str(target), status=status))
    output.emit(SkillInstallListResponse(skills=tuple(results)))
