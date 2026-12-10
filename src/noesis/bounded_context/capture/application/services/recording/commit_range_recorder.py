"""Adds the commits a repository gained since the session last looked to the session."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from noesis.bounded_context.capture.application.dtos import (
    CaptureOutcomeDto,
    CaptureOutcomeEnum,
    RepositoryLocationDto,
)
from noesis.bounded_context.capture.application.ports.vcs import MAX_RANGE_COMMITS, IVcsReader
from noesis.bounded_context.capture.domain.entities import CaptureSession
from noesis.bounded_context.capture.domain.services import HistoryReconciler
from noesis.bounded_context.capture.domain.specifications import (
    HeadCandidate,
    NewCommitCandidateSpecification,
)
from noesis.bounded_context.capture.domain.value_objects import (
    CommitRecord,
    HeadMovementEnum,
    RepoId,
    Resolution,
    WorktreeHead,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RangeResult:
    """What recording did to the (unsaved) session.

    Attributes:
        outcome: How it ended.
        detail: Human detail (commit subjects, ambiguous worktrees).
        changed: Whether the session was modified and must be saved.
        rewrite_detail: What reconciling rewritten history did (None when history was intact);
            the handler journals it as its own `history_rewritten` entry.
    """

    outcome: CaptureOutcomeEnum
    detail: str
    changed: bool
    rewrite_detail: str | None = None

    def rewrite_outcome(self, session_id: str) -> CaptureOutcomeDto | None:
        """The `history_rewritten` outcome to journal before `outcome`, if history was rewritten."""
        if self.rewrite_detail is None:
            return None
        return CaptureOutcomeDto(
            session_id=session_id,
            outcome=CaptureOutcomeEnum.HISTORY_REWRITTEN,
            detail=self.rewrite_detail,
        )


class CommitRangeRecorder:
    """Records every new commit of every worktree, oldest first, for both record handlers.

    A worktree the session has a baseline for is exact: when its HEAD moved forward, the whole
    range `baseline..HEAD` is recorded, however long ago it was committed. Only a worktree
    without a baseline falls back to the recency window, and recording only its HEAD; several
    such candidates (after the hint narrowed them) are ambiguous and nothing is guessed. The
    baseline never advances past a commit that was not recorded: a worktree whose HEAD moved forward
    but whose range comes back empty (git failed, or only merge commits) keeps its old baseline, and
    so does one whose ancestry could not be determined (nothing is recorded for it that turn).

    Before recording, pending work is reconciled with history: a pending commit that is no longer
    reachable is replaced by its rewritten twin (same patch id) or dropped, and a worktree whose
    HEAD moved backwards or sideways (reset, rebase, amend, force-push) records nothing and has its
    baseline moved to HEAD.
    """

    def __init__(self, *, vcs: IVcsReader, candidates: NewCommitCandidateSpecification) -> None:
        self._vcs: IVcsReader = vcs
        self._candidates: NewCommitCandidateSpecification = candidates
        self._reconciler: HistoryReconciler = HistoryReconciler()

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

        movements, unknown = await self._movements(session, heads)
        rewrite_detail: str | None = await self._reconcile(
            session, location, repo, heads, movements, now=now
        )
        fresh: list[WorktreeHead] = []
        held: list[WorktreeHead] = []
        truncated: bool = False
        for head in heads:
            if head.path in unknown:
                held.append(head)
                continue
            baseline_sha: str | None = session.observed_heads.get(head.path)
            if not self._candidates.is_satisfied_by(
                HeadCandidate(head=head, baseline_sha=baseline_sha, now=now)
            ):
                continue
            if baseline_sha is None:
                fresh.append(head)
            elif movements.get(head.path) is HeadMovementEnum.ADVANCED:
                ranged = await self._vcs.commits_since(Path(head.path), baseline_sha)
                if not ranged:
                    held.append(head)
                truncated = truncated or len(ranged) >= MAX_RANGE_COMMITS
                for ranged_commit in ranged:
                    await add(ranged_commit, head)
            # BEHIND and DIVERGED record nothing: the baseline below simply moves to HEAD
        chosen: list[WorktreeHead] = _narrow(fresh, hint)
        held += fresh
        if len(chosen) == 1:
            commit: CommitRecord | None = await self._vcs.head_commit(Path(chosen[0].path))
            if commit is not None:
                await add(commit, chosen[0])
                held.remove(chosen[0])
        moved: bool = session.observe_heads(_baseline(session, heads, held), now=now)
        changed: bool = moved or bool(records) or rewrite_detail is not None
        if records:
            kind = CaptureOutcomeEnum.MARKED if added else CaptureOutcomeEnum.ALREADY_PENDING
            subjects: str = ", ".join(commit.subject for commit in records)
            note: str = f" (range truncated to {MAX_RANGE_COMMITS} newest)" if truncated else ""
            return RangeResult(
                outcome=kind,
                detail=f"{len(records)} commit(s): {subjects}{note}",
                changed=changed,
                rewrite_detail=rewrite_detail,
            )
        if len(chosen) > 1:
            return RangeResult(
                outcome=CaptureOutcomeEnum.AMBIGUOUS_WORKTREE,
                detail=_describe(chosen),
                changed=changed,
                rewrite_detail=rewrite_detail,
            )
        return RangeResult(
            outcome=CaptureOutcomeEnum.NO_NEW_COMMIT,
            detail=f"{len(heads)} worktree(s)",
            changed=changed,
            rewrite_detail=rewrite_detail,
        )

    async def _movements(
        self, session: CaptureSession, heads: list[WorktreeHead]
    ) -> tuple[dict[str, HeadMovementEnum], set[str]]:
        """How each worktree with a baseline moved (worktrees whose HEAD did not move are absent),
        and the paths whose ancestry git could not tell (they keep their baseline untouched)."""
        movements: dict[str, HeadMovementEnum] = {}
        unknown: set[str] = set()
        for head in heads:
            baseline_sha: str | None = session.observed_heads.get(head.path)
            if baseline_sha is None or baseline_sha == head.sha:
                continue
            root = Path(head.path)
            ahead: bool | None = await self._vcs.is_ancestor(root, baseline_sha, head.sha)
            behind: bool | None = False
            if ahead is False:
                behind = await self._vcs.is_ancestor(root, head.sha, baseline_sha)
            if ahead is None or behind is None:
                unknown.add(head.path)
                continue
            movements[head.path] = HeadMovementEnum.of(ahead=ahead, behind=behind)
        return movements, unknown

    async def _reconcile(
        self,
        session: CaptureSession,
        location: RepositoryLocationDto,
        repo: RepoId,
        heads: list[WorktreeHead],
        movements: dict[str, HeadMovementEnum],
        *,
        now: datetime,
    ) -> str | None:
        """Make pending work survive rewritten history; returns the journal detail, if any.

        Unreachable pending commits are replaced by the twin the rewritten side holds (same patch
        id, searched in `old baseline..HEAD` of each diverged worktree) or dropped. The baselines
        of diverged and backwards worktrees are moved to HEAD by the caller.
        """
        reset: list[str] = [
            path
            for path, movement in movements.items()
            if movement in {HeadMovementEnum.BEHIND, HeadMovementEnum.DIVERGED}
        ]
        diverged: list[WorktreeHead] = [
            head for head in heads if movements.get(head.path) is HeadMovementEnum.DIVERGED
        ]
        resolution: Resolution = Resolution()
        if session.pending and _belongs_to(session, repo, location):
            shas: list[str] = [commit.sha for commit in session.pending]
            reachable: set[str] = await self._vcs.reachable(location.root, shas)
            twins: dict[str, CommitRecord] = {}
            if len(reachable) < len(shas):
                for head in diverged:
                    baseline_sha: str = session.observed_heads[head.path]
                    for commit in await self._vcs.commits_since(Path(head.path), baseline_sha):
                        if commit.patch_id:
                            twins.setdefault(commit.patch_id, commit)
            resolution = self._reconciler.resolve(session.pending, reachable, twins)
            session.reconcile_pending(resolution, now=now)
        if not resolution.changed and not reset:
            return None
        rewritten: int = len(resolution.replaced)
        superseded: int = len(resolution.superseded) if diverged else 0
        dropped: int = 0 if diverged else len(resolution.superseded)
        detail: str = f"{rewritten} rewritten, {superseded} superseded, {dropped} dropped"
        if reset:
            detail += f", baseline reset ({', '.join(reset)})"
        return detail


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


def _belongs_to(session: CaptureSession, repo: RepoId, location: RepositoryLocationDto) -> bool:
    """Whether the pending commits are of this repository (another one's are not ours to judge)."""
    if session.repo_id is not None:
        return session.repo_id == repo.value
    return session.repository_path in (None, str(location.root))
