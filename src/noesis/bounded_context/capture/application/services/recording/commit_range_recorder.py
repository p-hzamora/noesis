"""Adds the commits a repository gained since the session last looked to the session."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from noesis.bounded_context.capture.application.dtos import (
    CaptureOutcomeEnum,
    RepositoryLocationDto,
)
from noesis.bounded_context.capture.application.ports.vcs import IVcsReader
from noesis.bounded_context.capture.domain.entities import CaptureSession
from noesis.bounded_context.capture.domain.specifications import (
    HeadCandidate,
    NewCommitCandidateSpecification,
)
from noesis.bounded_context.capture.domain.value_objects import (
    CommitRecord,
    RepoId,
    WorktreeHead,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RangeResult:
    """What recording did to the (unsaved) session.

    Attributes:
        outcome: How it ended.
        detail: Human detail (commit subjects, ambiguous worktrees).
        changed: Whether the session was modified and must be saved.
    """

    outcome: CaptureOutcomeEnum
    detail: str
    changed: bool


class CommitRangeRecorder:
    """Records every new commit of every worktree, oldest first, for both record handlers.

    A worktree the session has a baseline for is exact: when its HEAD moved forward, the whole
    range `baseline..HEAD` is recorded, however long ago it was committed. Only a worktree
    without a baseline falls back to the recency window, and recording only its HEAD; several
    such candidates (after the hint narrowed them) are ambiguous and nothing is guessed. The
    baseline never advances past a commit that was not recorded.
    """

    def __init__(self, *, vcs: IVcsReader, candidates: NewCommitCandidateSpecification) -> None:
        self._vcs: IVcsReader = vcs
        self._candidates: NewCommitCandidateSpecification = candidates

    async def record(
        self,
        session: CaptureSession,
        location: RepositoryLocationDto,
        heads: list[WorktreeHead],
        *,
        hint: Path | None,
        now: datetime,
    ) -> RangeResult:
        """Record the new commits in `session` (not saved) and move its baseline."""
        repo: RepoId = RepoId.derive(location.name, str(location.common_dir))
        records: list[CommitRecord] = []
        added: int = 0

        async def add(commit: CommitRecord, head: WorktreeHead) -> None:
            nonlocal added
            if session.record_commit(
                commit.committed_in(worktree=head.path, branch=head.branch),
                repository_path=str(location.root),
                repo_id=repo.value,
                now=now,
            ):
                added += 1
            records.append(commit)

        fresh: list[WorktreeHead] = []
        for head in heads:
            baseline_sha: str | None = session.observed_heads.get(head.path)
            if not self._candidates.is_satisfied_by(
                HeadCandidate(head=head, baseline_sha=baseline_sha, now=now)
            ):
                continue
            if baseline_sha is None:
                fresh.append(head)
            elif await self._vcs.is_ancestor(Path(head.path), baseline_sha, head.sha):
                for commit in await self._vcs.commits_since(Path(head.path), baseline_sha):
                    await add(commit, head)
            else:
                await self._catch_up_diverged(head, baseline_sha)
        chosen: list[WorktreeHead] = _narrow(fresh, hint)
        held: list[WorktreeHead] = list(fresh)
        if len(chosen) == 1:
            commit: CommitRecord | None = await self._vcs.head_commit(Path(chosen[0].path))
            if commit is not None:
                await add(commit, chosen[0])
                held.remove(chosen[0])
        moved: bool = session.observe_heads(_baseline(session, heads, held), now=now)
        changed: bool = moved or bool(records)
        if records:
            kind = CaptureOutcomeEnum.MARKED if added else CaptureOutcomeEnum.ALREADY_PENDING
            subjects: str = ", ".join(commit.subject for commit in records)
            return RangeResult(
                outcome=kind, detail=f"{len(records)} commit(s): {subjects}", changed=changed
            )
        if len(chosen) > 1:
            return RangeResult(
                outcome=CaptureOutcomeEnum.AMBIGUOUS_WORKTREE,
                detail=_describe(chosen),
                changed=changed,
            )
        return RangeResult(
            outcome=CaptureOutcomeEnum.NO_NEW_COMMIT,
            detail=f"{len(heads)} worktree(s)",
            changed=changed,
        )

    async def _catch_up_diverged(self, head: WorktreeHead, baseline_sha: str) -> None:
        """HEAD is not a descendant of the baseline (behind or rewritten): nothing is recorded
        here and the baseline simply moves to HEAD."""
        return None


def _narrow(candidates: list[WorktreeHead], hint: Path | None) -> list[WorktreeHead]:
    """The candidates the hint points into, when that settles a choice between several."""
    if len(candidates) < 2 or hint is None:
        return candidates
    named: list[WorktreeHead] = [
        head for head in candidates if hint == Path(head.path) or Path(head.path) in hint.parents
    ]
    return named if len(named) == 1 else candidates


def _baseline(
    session: CaptureSession, heads: list[WorktreeHead], unrecorded: list[WorktreeHead]
) -> dict[str, str]:
    """HEADs to remember: every current worktree, except that an unrecorded candidate keeps the
    HEAD seen before (or none), so it is still a candidate next time (the baseline never
    advances past a commit that was not recorded). Worktrees that are gone drop out."""
    held: set[str] = {head.path for head in unrecorded}
    baseline: dict[str, str] = {}
    for head in heads:
        if head.path not in held:
            baseline[head.path] = head.sha
        elif head.path in session.observed_heads:
            baseline[head.path] = session.observed_heads[head.path]
    return baseline


def _describe(candidates: list[WorktreeHead]) -> str:
    return ", ".join(f"{head.path} ({head.sha[:8]})" for head in candidates)
