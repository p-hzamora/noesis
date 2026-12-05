"""Read-only questions about a repository."""

import abc
from collections.abc import Sequence
from pathlib import Path

from noesis.bounded_context.capture.application.dtos import RepositoryLocationDto
from noesis.bounded_context.capture.domain.value_objects import CommitRecord, WorktreeHead

MAX_RANGE_COMMITS: int = 50
MAX_COMMIT_STAT_LINES: int = 15


class IVcsReader(abc.ABC):
    """What Capture asks version control."""

    @abc.abstractmethod
    async def common_dir(self, cwd: Path) -> RepositoryLocationDto | None:
        """The repository containing `cwd` (the same for every linked worktree), or None."""
        ...

    @abc.abstractmethod
    async def worktrees(self, common_dir: Path) -> list[WorktreeHead]:
        """HEAD of every worktree of the repository (the bare folder itself excluded)."""
        ...

    @abc.abstractmethod
    async def head_commit(self, root: Path) -> CommitRecord | None:
        """HEAD with its subject and size, or None in an empty repository."""
        ...

    @abc.abstractmethod
    async def branch(self, root: Path) -> str:
        """Current branch name."""
        ...

    @abc.abstractmethod
    async def stat_lines(self, root: Path, shas: Sequence[str], *, limit: int) -> list[str]:
        """`--stat` lines (names and counts, never the diff) of the commits, at most `limit`."""
        ...

    @abc.abstractmethod
    async def commits_since(self, root: Path, baseline_sha: str | None) -> list[CommitRecord]:
        """Commits of `baseline_sha..HEAD`, oldest first.

        Follows the first parent and skips merges, so commits a `pull` brought in from teammates'
        merges are not counted. At most `MAX_RANGE_COMMITS` (the newest ones) are returned. Each
        record carries `stat_lines` (at most `MAX_COMMIT_STAT_LINES`) and its `patch_id`.

        A `None` baseline has no range, so the result is empty (the caller seeds the baseline or
        records HEAD alone through `head_commit`). An unknown baseline also gives an empty list.
        """
        ...

    @abc.abstractmethod
    async def is_ancestor(self, root: Path, ancestor: str, descendant: str) -> bool:
        """Whether `ancestor` is reachable from `descendant` (a commit is its own ancestor).

        False when either commit is unknown: the reader never raises.
        """
        ...

    @abc.abstractmethod
    async def reachable(self, root: Path, shas: Sequence[str]) -> set[str]:
        """The subset of `shas` reachable from any branch, remote branch, tag or HEAD."""
        ...

    @abc.abstractmethod
    async def patch_ids(self, root: Path, shas: Sequence[str]) -> dict[str, str]:
        """Stable patch id of each commit (same change, same id, even after amend or rebase).

        Merge and empty commits have no patch id and are omitted.
        """
        ...
