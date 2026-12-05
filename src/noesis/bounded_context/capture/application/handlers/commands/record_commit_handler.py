"""Record a finished commit as pending work (the PostToolUse path: no transcript)."""

from pathlib import Path

from noesis.bounded_context.capture.application.dtos import (
    CaptureOutcomeDto,
    CaptureOutcomeEnum,
    RepositoryLocationDto,
)
from noesis.bounded_context.capture.application.handlers.types import UnitOfWorkFactory
from noesis.bounded_context.capture.application.ports.registry import IRepoRegistry
from noesis.bounded_context.capture.application.ports.vcs import IVcsReader
from noesis.bounded_context.capture.application.services.journaling import CaptureJournalRecorder
from noesis.bounded_context.capture.application.services.provisioning import SessionProvisioner
from noesis.bounded_context.capture.application.services.recording import (
    CommitRangeRecorder,
    RangeResult,
)
from noesis.bounded_context.capture.domain.entities import CaptureSession
from noesis.bounded_context.capture.domain.value_objects import RepoId, SessionId, WorktreeHead
from noesis.shared_kernel.application.handlers import IHandler
from noesis.shared_kernel.application.ports.clock import IClock
from noesis.utils import FrozenObject

AUTO_ENABLED_DETAIL: str = "auto, live"


class RecordCommitCommand(FrozenObject):
    """A git commit just finished in the session.

    Attributes:
        session_id: The (already resolved) session id.
        cwd: Working directory of the session.
        worktree_hint: Worktree the commit command named (`cd <dir> && git commit`), when the
            delivery layer could tell. Only a tiebreaker between several candidate worktrees.
    """

    session_id: str
    cwd: Path
    worktree_hint: Path | None = None


class RecordCommitHandler(IHandler[RecordCommitCommand, CaptureOutcomeDto]):
    """Records the commits a git commit command just made (the PostToolUse fast path).

    Delegates to `CommitRangeRecorder`, so the whole range since the session's baseline is
    recorded. Without a baseline, one recent worktree is recorded; several are narrowed by the
    hint, and when that still leaves several nothing is recorded (`ambiguous_worktree`).
    """

    def __init__(
        self,
        *,
        uow_factory: UnitOfWorkFactory,
        vcs: IVcsReader,
        clock: IClock,
        recorder: CaptureJournalRecorder,
        registry: IRepoRegistry,
        ranges: CommitRangeRecorder,
        provisioner: SessionProvisioner,
    ) -> None:
        self._registry: IRepoRegistry = registry
        self._uow_factory: UnitOfWorkFactory = uow_factory
        self._vcs: IVcsReader = vcs
        self._clock: IClock = clock
        self._recorder: CaptureJournalRecorder = recorder
        self._ranges: CommitRangeRecorder = ranges
        self._provisioner: SessionProvisioner = provisioner

    async def handle(self, action: RecordCommitCommand) -> CaptureOutcomeDto:
        """Mark the commit(s), or say why not."""
        session_id = SessionId(value=action.session_id)
        outcome, rewritten, enabled = await self._record(session_id, action)
        if enabled is not None:
            await self._recorder.record(enabled)
        if rewritten is not None:
            await self._recorder.record(rewritten)
        return await self._recorder.record(outcome)

    async def _record(
        self, session_id: SessionId, action: RecordCommitCommand
    ) -> tuple[CaptureOutcomeDto, CaptureOutcomeDto | None, CaptureOutcomeDto | None]:
        async with self._uow_factory(session_id) as uow:
            location: RepositoryLocationDto | None = await self._vcs.common_dir(action.cwd)
            if location is None:
                return (
                    _outcome(session_id, CaptureOutcomeEnum.NOT_IN_REPO, str(action.cwd)),
                    None,
                    None,
                )
            repo_id = RepoId.derive(location.name, str(location.common_dir))
            stored: CaptureSession | None = await uow.sessions.get(session_id)
            session: CaptureSession | None = self._provisioner.provision(
                stored, session_id, str(repo_id)
            )
            if session is None or not session.enabled:
                return _outcome(session_id, CaptureOutcomeEnum.NOT_OPTED_IN), None, None
            created: bool = stored is None
            await self._registry.register(repo_id, location.root)
            heads: list[WorktreeHead] = await self._vcs.worktrees(location.common_dir)
            result: RangeResult = await self._ranges.record(
                session, location, heads, hint=action.worktree_hint, now=self._clock.now()
            )
            if result.changed or created:
                await uow.sessions.save(session)
                await uow.commit()
        return (
            _outcome(session_id, result.outcome, result.detail),
            result.rewrite_outcome(session_id.value),
            _outcome(session_id, CaptureOutcomeEnum.ENABLED, AUTO_ENABLED_DETAIL)
            if created
            else None,
        )


def _outcome(
    session_id: SessionId, kind: CaptureOutcomeEnum, detail: str = ""
) -> CaptureOutcomeDto:
    return CaptureOutcomeDto(session_id=session_id.value, outcome=kind, detail=detail)
