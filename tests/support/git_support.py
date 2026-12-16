"""Real git repositories for tests: a local bare repository stands in for origin."""

import json
import os
import subprocess
from pathlib import Path

import pytest


def isolate_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """Commit without the user's git configuration and never prompt."""
    for name, value in {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
    }.items():
        monkeypatch.setenv(name, value)


def git(cwd: Path, *args: str) -> str:
    """stdout of `git -C cwd args`; raises when git fails."""
    result = subprocess.run(
        ["git", "-C", str(cwd), "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def commit(repo: Path, name: str) -> str:
    """Create file `name` in `repo`, commit it and return the new HEAD sha."""
    (repo / name).write_text(name, encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", name)
    return git(repo, "rev-parse", "HEAD")


class GitWorld:
    """An origin, a second clone that publishes, and the checkout under test."""

    def __init__(self, root: Path) -> None:
        self.origin: Path = root / "origin.git"
        self.publisher: Path = root / "publisher"
        self.checkout: Path = root / "checkout"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.publisher)], check=True)
        git(self.publisher, "checkout", "-q", "-b", "main")
        (self.publisher / "src/noesis").mkdir(parents=True)
        self.base: str = commit(self.publisher, "src/noesis/__init__.py")
        git(self.publisher, "push", "-q", "origin", "main")
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.checkout)], check=True)

    @property
    def package_dir(self) -> Path:
        """Where the package lives inside the checkout."""
        return self.checkout / "src/noesis"

    def publish(self, name: str) -> str:
        """Push a new commit to origin from the publisher clone; returns its sha."""
        sha: str = commit(self.publisher, name)
        git(self.publisher, "push", "-q", "origin", "main")
        return sha


def init_repo(path: Path, *, bare: bool = False) -> Path:
    """A fresh repository on `main` (with one commit unless `bare`); returns its resolved path."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "-q", "-b", "main", *(["--bare"] if bare else []), str(path)], check=True
    )
    if not bare:
        commit(path, "README.md")
    return path.resolve()


def add_worktree(repo: Path, path: Path, branch: str) -> Path:
    """A linked worktree of `repo` on a new `branch`; returns its resolved path."""
    git(repo, "worktree", "add", "-q", "-b", branch, str(path))
    return path.resolve()


def installed_package(
    site_packages: Path,
    direct_url: dict[str, object] | None,
    extras: dict[str, tuple[str, ...]] | None = None,
    installed: tuple[str, ...] = (),
) -> Path:
    """An installed `noesis` as uv lays it out: the package folder beside its dist-info.

    `direct_url` is written as the PEP 610 `direct_url.json` (None: none, as from an index).
    `extras` maps each declared extra to the distributions it requires; `installed` names the
    other distributions present in `site_packages`. Returns the package folder.
    """
    package_dir: Path = site_packages / "noesis"
    package_dir.mkdir(parents=True)
    (package_dir / "__init__.py").write_text("", encoding="utf-8")
    dist_info: Path = site_packages / "noesis-0.2.0.dist-info"
    dist_info.mkdir()
    metadata: list[str] = ["Metadata-Version: 2.4", "Name: noesis", "Version: 0.2.0"]
    metadata.append("Requires-Dist: typer<1,>=0.20")
    for extra, requirements in (extras or {}).items():
        metadata.append(f"Provides-Extra: {extra}")
        metadata += [f"Requires-Dist: {name}>=1; extra == '{extra}'" for name in requirements]
    (dist_info / "METADATA").write_text("\n".join(metadata) + "\n", encoding="utf-8")
    for name in installed:
        other: Path = site_packages / f"{name.replace('-', '_')}-1.0.dist-info"
        other.mkdir()
        (other / "METADATA").write_text(
            f"Metadata-Version: 2.4\nName: {name}\nVersion: 1.0\n", encoding="utf-8"
        )
    if direct_url is not None:
        (dist_info / "direct_url.json").write_text(json.dumps(direct_url), encoding="utf-8")
    return package_dir


def git_direct_url(url: str, commit_id: str, revision: str | None = "main") -> dict[str, object]:
    """The `direct_url.json` uv writes for `git+<url>@<revision>`."""
    vcs_info: dict[str, object] = {"vcs": "git", "commit_id": commit_id}
    if revision is not None:
        vcs_info["requested_revision"] = revision
    return {"url": url, "vcs_info": vcs_info}
