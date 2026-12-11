"""Wires the Capture context's handlers."""

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from noesis.bounded_context.capture.application.handlers.commands import (
    DisableCaptureHandler,
    EnableCaptureHandler,
    FlushCaptureHandler,
    RecordCommitHandler,
    RecordNewCommitsHandler,
)
from noesis.bounded_context.capture.application.handlers.queries import (
    GetCaptureStatusHandler,
    ListCaptureRunsHandler,
    ListRecentCaptureRunsHandler,
    ResolveSessionIdentityHandler,
)
from noesis.bounded_context.capture.application.ports.transcript import ITranscriptReader
from noesis.bounded_context.capture.application.ports.uow import ICaptureUnitOfWork
from noesis.bounded_context.capture.application.services.identity import SessionIdentityResolver
from noesis.bounded_context.capture.application.services.journaling import CaptureJournalRecorder
from noesis.bounded_context.capture.application.services.provisioning import SessionProvisioner
from noesis.bounded_context.capture.application.services.publishing import (
    WorkBriefPublisherResolver,
)
from noesis.bounded_context.capture.application.services.recording import CommitRangeRecorder
from noesis.bounded_context.capture.domain.services import SessionIdGenerator
from noesis.bounded_context.capture.domain.specifications import (
    NewCommitCandidateSpecification,
    OutsideDebounceSpecification,
    SignificantChangeSpecification,
)
from noesis.bounded_context.capture.domain.value_objects import CaptureModeEnum, SessionId
from noesis.bounded_context.capture.infrastructure.outbound.identity import (
    ChainSessionIdentitySourceAdapter,
    CodexSessionIdentitySourceAdapter,
    StaticSessionIdentitySourceAdapter,
)
from noesis.bounded_context.capture.infrastructure.outbound.journal import (
    JsonlCaptureJournalAdapter,
)
from noesis.bounded_context.capture.infrastructure.outbound.persistence import (
    JsonFileCaptureSessionRepositoryAdapter,
    JsonFileCaptureSessionTreeReaderAdapter,
    JsonFileCaptureUnitOfWorkAdapter,
)
from noesis.bounded_context.capture.infrastructure.outbound.persistence.mappers import (
    CaptureSessionMapper,
)
from noesis.bounded_context.capture.infrastructure.outbound.publishing import (
    BriefFiles,
    DetachedProcessWorkBriefPublisherAdapter,
    DryRunWorkBriefPublisherAdapter,
)
from noesis.bounded_context.capture.infrastructure.outbound.registry import (
    JsonFileRepoRegistryAdapter,
)
from noesis.bounded_context.capture.infrastructure.outbound.transcript import (
    ClaudeCodeTranscriptReaderAdapter,
    CodexTranscriptReaderAdapter,
)
from noesis.bounded_context.capture.infrastructure.outbound.vcs import GitCliVcsReaderAdapter
from noesis.core import Environment
from noesis.core.git_root import repository_name
from noesis.shared_kernel.infrastructure.outbound.clock import SystemClockAdapter

CAPTURE_FOLDER: str = "capture"
LOCK_TIMEOUT_SECONDS: float = 10.0
NEW_COMMIT_WINDOW_SECONDS: float = 120.0


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptureHandlers:
    """The Capture context's inbound actions, wired.

    Attributes:
        enable: Switch capture on.
        disable: Switch capture off.
        record_commit: Record a finished commit.
        record_new_commits: Record every commit made since the session last looked.
        flush: Hand pending work over when ready.
        status: Session status.
        runs: Session journal.
        recent: Most recent journal entries across every session.
        resolve: Which stored session id a command runs under.
    """

    enable: EnableCaptureHandler
    disable: DisableCaptureHandler
    record_commit: RecordCommitHandler
    record_new_commits: RecordNewCommitsHandler
    flush: FlushCaptureHandler
    status: GetCaptureStatusHandler
    runs: ListCaptureRunsHandler
    recent: ListRecentCaptureRunsHandler
    resolve: ResolveSessionIdentityHandler


def curator_command(environment: Environment) -> list[str]:
    """How a detached child re-enters noesis with the same configuration file."""
    return [sys.executable, "-m", "noesis", "--env-file", str(environment.env_file)]


def curate_brief_argv(environment: Environment, brief_file: Path) -> list[str]:
    """The whole argv of the detached child that curates `brief_file` (D-012).

    Capture never names the consumer's command; this composition root does.
    """
    return [
        *curator_command(environment),
        "curate",
        "brief",
        "--brief-file",
        str(brief_file),
        "--json",
    ]


class CaptureAgentEnum(StrEnum):
    """The agent whose sessions are captured."""

    CLAUDE_CODE = "claude-code"
    CODEX = "codex"


TRANSCRIPT_READERS: Mapping[CaptureAgentEnum, type[ITranscriptReader]] = {
    CaptureAgentEnum.CLAUDE_CODE: ClaudeCodeTranscriptReaderAdapter,
    CaptureAgentEnum.CODEX: CodexTranscriptReaderAdapter,
}


def build_capture(
    environment: Environment, agent: CaptureAgentEnum = CaptureAgentEnum.CLAUDE_CODE
) -> CaptureHandlers:
    """Wire the Capture handlers for `environment`.

    Args:
        environment: Loaded settings.
        agent: Whose transcripts the flush reads.

    Returns:
        The wired handlers.
    """
    root: Path = environment.runtime.state_dir / CAPTURE_FOLDER
    clock = SystemClockAdapter()
    mapper = CaptureSessionMapper()
    journal = JsonlCaptureJournalAdapter(root / "journal")
    recorder = CaptureJournalRecorder(journal=journal, clock=clock, trace=environment.capture.trace)
    vcs = GitCliVcsReaderAdapter(repository_name=repository_name)
    files = BriefFiles(root / "briefs")

    def unit_of_work(session_id: SessionId) -> ICaptureUnitOfWork:
        return JsonFileCaptureUnitOfWorkAdapter(
            JsonFileCaptureSessionRepositoryAdapter(root / "sessions", mapper),
            session_id,
            lock_timeout_seconds=LOCK_TIMEOUT_SECONDS,
        )

    registry = JsonFileRepoRegistryAdapter(
        root / "repos.json", lock_timeout_seconds=LOCK_TIMEOUT_SECONDS
    )
    generator = SessionIdGenerator()
    resolver = SessionIdentityResolver(
        identity=ChainSessionIdentitySourceAdapter(
            [  # harness sources first, then the variable a user exports
                CodexSessionIdentitySourceAdapter(
                    environment.identity.codex_thread_id, environment.identity.codex_session_id
                ),
                StaticSessionIdentitySourceAdapter(environment.identity.noesis_session_id),
            ]
        ),
        vcs=vcs,
        generator=generator,
    )
    publishers = WorkBriefPublisherResolver(
        {
            CaptureModeEnum.LIVE: DetachedProcessWorkBriefPublisherAdapter(
                files=files,
                argv_of=lambda brief_file: curate_brief_argv(environment, brief_file),
                environment=dict(os.environ),
                clock=clock,
            ),
            CaptureModeEnum.DRY_RUN: DryRunWorkBriefPublisherAdapter(files=files, clock=clock),
        }
    )
    ranges = CommitRangeRecorder(
        vcs=vcs, candidates=NewCommitCandidateSpecification(NEW_COMMIT_WINDOW_SECONDS)
    )
    provisioner = SessionProvisioner(auto_enable=environment.capture.auto_enable, clock=clock)
    return CaptureHandlers(
        enable=EnableCaptureHandler(
            uow_factory=unit_of_work, clock=clock, recorder=recorder, registry=registry
        ),
        disable=DisableCaptureHandler(uow_factory=unit_of_work, clock=clock, recorder=recorder),
        record_commit=RecordCommitHandler(
            uow_factory=unit_of_work,
            vcs=vcs,
            clock=clock,
            recorder=recorder,
            registry=registry,
            ranges=ranges,
            provisioner=provisioner,
        ),
        record_new_commits=RecordNewCommitsHandler(
            uow_factory=unit_of_work,
            vcs=vcs,
            clock=clock,
            recorder=recorder,
            registry=registry,
            ranges=ranges,
            provisioner=provisioner,
        ),
        flush=FlushCaptureHandler(
            uow_factory=unit_of_work,
            transcripts=TRANSCRIPT_READERS[agent](),
            vcs=vcs,
            publishers=publishers,
            clock=clock,
            recorder=recorder,
            debounce=OutsideDebounceSpecification(environment.capture.debounce_seconds),
            significance=SignificantChangeSpecification(
                min_files=environment.capture.min_files, min_lines=environment.capture.min_lines
            ),
        ),
        status=GetCaptureStatusHandler(uow_factory=unit_of_work),
        runs=ListCaptureRunsHandler(
            journal=journal, tree=JsonFileCaptureSessionTreeReaderAdapter(root / "sessions")
        ),
        recent=ListRecentCaptureRunsHandler(journal=journal, generator=generator),
        resolve=ResolveSessionIdentityHandler(resolver=resolver),
    )
