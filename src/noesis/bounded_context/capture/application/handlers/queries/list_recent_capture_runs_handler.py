"""Show the most recent journal entries across every session."""

from pydantic import Field

from noesis.bounded_context.capture.application.dtos import (
    RecentCaptureRunDto,
    RecentCaptureRunListDto,
)
from noesis.bounded_context.capture.application.ports.journal import ICaptureJournal
from noesis.bounded_context.capture.domain.services import SessionIdGenerator
from noesis.bounded_context.capture.domain.value_objects import RepoId
from noesis.shared_kernel.application.handlers import IHandler
from noesis.utils import FrozenObject


class ListRecentCaptureRunsQuery(FrozenObject):
    """Recent journal entries of all sessions.

    Attributes:
        limit: Most recent entries to return.
    """

    limit: int = Field(default=50, ge=1, le=1000)


class ListRecentCaptureRunsHandler(IHandler[ListRecentCaptureRunsQuery, RecentCaptureRunListDto]):
    """Reads every session journal and keeps the newest `limit` entries, newest first. Read-only."""

    def __init__(self, *, journal: ICaptureJournal, generator: SessionIdGenerator) -> None:
        self._journal: ICaptureJournal = journal
        self._generator: SessionIdGenerator = generator

    async def handle(self, action: ListRecentCaptureRunsQuery) -> RecentCaptureRunListDto:
        """The newest entries of all journals, each tagged with its session and repository."""
        runs: list[RecentCaptureRunDto] = []
        for session_id in await self._journal.sessions():
            repo: RepoId | None = self._generator.repo_of(session_id)
            label: str = self._generator.label(session_id)
            runs += [
                RecentCaptureRunDto.model_validate(
                    {
                        **run.model_dump(),
                        "session_id": session_id.value,
                        "repo_id": repo.value if repo else "",
                        "session_label": label,
                    }
                )
                for run in await self._journal.read(session_id)
            ]
        runs.sort(key=lambda run: run.at, reverse=True)  # stable: ties keep session/journal order
        return RecentCaptureRunListDto(runs=tuple(runs[: action.limit]))
