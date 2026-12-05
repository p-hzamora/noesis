"""Capture use cases: enable/disable, record a commit, flush, status and journal."""

from datetime import timedelta
from pathlib import Path
from typing import Self

import pytest
from tests.support.capture_support import (
    REPO,
    SESSION,
    START,
    FakeTranscripts,
    FakeVcs,
    FixedClock,
    InMemoryCaptureSessionRepository,
    InMemoryCaptureSessionTreeReader,
    InMemoryCaptureUnitOfWork,
    InMemoryJournal,
    RecordingPublisher,
    RecordingRepoRegistry,
    a_commit,
)

from noesis.bounded_context.capture.application.dtos import (
    CaptureOutcomeEnum,
    CaptureRunDto,
    TranscriptSnapshotDto,
)
from noesis.bounded_context.capture.application.handlers.commands import (
    DisableCaptureCommand,
    DisableCaptureHandler,
    EnableCaptureCommand,
    EnableCaptureHandler,
    FlushCaptureCommand,
    FlushCaptureHandler,
    RecordCommitCommand,
    RecordCommitHandler,
    RecordNewCommitsCommand,
    RecordNewCommitsHandler,
)
from noesis.bounded_context.capture.application.handlers.queries import (
    GetCaptureStatusHandler,
    GetCaptureStatusQuery,
    ListCaptureRunsHandler,
    ListCaptureRunsQuery,
)
from noesis.bounded_context.capture.application.ports.vcs import MAX_RANGE_COMMITS
from noesis.bounded_context.capture.application.services.journaling import CaptureJournalRecorder
from noesis.bounded_context.capture.application.services.provisioning import SessionProvisioner
from noesis.bounded_context.capture.application.services.publishing import (
    WorkBriefPublisherResolver,
)
from noesis.bounded_context.capture.application.services.recording import CommitRangeRecorder
from noesis.bounded_context.capture.domain.specifications import (
    NewCommitCandidateSpecification,
    OutsideDebounceSpecification,
    SignificantChangeSpecification,
)
from noesis.bounded_context.capture.domain.value_objects import CaptureModeEnum, SessionId
from noesis.exceptions import CaptureSessionNotFoundError

pytestmark = pytest.mark.unit


class _World:
    def __init__(
        self,
        *,
        trace: bool = False,
        auto_enable: bool = False,
        min_files: int = 2,
        min_lines: int = 20,
        fail: bool = False,
    ) -> None:
        self.repository = InMemoryCaptureSessionRepository()
        self.clock = FixedClock(START)
        self.journal = InMemoryJournal()
        self.vcs = FakeVcs()
        self.transcripts = FakeTranscripts()
        self.live = RecordingPublisher(fail=fail)
        self.dry = RecordingPublisher()
        self.registry = RecordingRepoRegistry()
        recorder = CaptureJournalRecorder(journal=self.journal, clock=self.clock, trace=trace)

        self.open_units: int = 0
        self.most_open_units: int = 0

        def unit_of_work(session_id: SessionId) -> InMemoryCaptureUnitOfWork:
            return _TrackedUnitOfWork(self)

        self.enable = EnableCaptureHandler(
            uow_factory=unit_of_work, clock=self.clock, recorder=recorder, registry=self.registry
        )
        self.disable = DisableCaptureHandler(
            uow_factory=unit_of_work, clock=self.clock, recorder=recorder
        )
        ranges = CommitRangeRecorder(
            vcs=self.vcs, candidates=NewCommitCandidateSpecification(window_seconds=120)
        )
        provisioner = SessionProvisioner(auto_enable=auto_enable, clock=self.clock)
        self.record_new = RecordNewCommitsHandler(
            uow_factory=unit_of_work,
            vcs=self.vcs,
            clock=self.clock,
            recorder=recorder,
            registry=self.registry,
            ranges=ranges,
            provisioner=provisioner,
        )
        self.record = RecordCommitHandler(
            uow_factory=unit_of_work,
            vcs=self.vcs,
            clock=self.clock,
            recorder=recorder,
            registry=self.registry,
            ranges=ranges,
            provisioner=provisioner,
        )
        self.flush = FlushCaptureHandler(
            uow_factory=unit_of_work,
            transcripts=self.transcripts,
            vcs=self.vcs,
            publishers=WorkBriefPublisherResolver(
                {CaptureModeEnum.LIVE: self.live, CaptureModeEnum.DRY_RUN: self.dry}
            ),
            clock=self.clock,
            recorder=recorder,
            debounce=OutsideDebounceSpecification(300),
            significance=SignificantChangeSpecification(min_files=min_files, min_lines=min_lines),
        )
        self.status = GetCaptureStatusHandler(uow_factory=unit_of_work)
        self.runs = ListCaptureRunsHandler(
            journal=self.journal, tree=InMemoryCaptureSessionTreeReader(self.repository)
        )

    async def on(self, mode: CaptureModeEnum | None = CaptureModeEnum.LIVE) -> None:
        await self.enable.handle(EnableCaptureCommand(session_id=SESSION, mode=mode))

    async def commit(
        self,
        sha: str = "a" * 40,
        *,
        files: int = 2,
        lines: int = 25,
        path: Path = REPO,
        branch: str = "main",
        hint: Path | None = None,
    ) -> CaptureOutcomeEnum:
        self.vcs.set_head(
            sha, path=path, branch=branch, files=files, lines=lines, at=self.clock.now()
        )
        return await self.hook(hint)

    async def hook(self, hint: Path | None = None) -> CaptureOutcomeEnum:
        command = RecordCommitCommand(session_id=SESSION, cwd=REPO, worktree_hint=hint)
        return (await self.record.handle(command)).outcome

    async def sweep(self) -> CaptureOutcomeEnum:
        command = RecordNewCommitsCommand(session_id=SESSION, cwd=REPO)
        return (await self.record_new.handle(command)).outcome

    async def stop(self, *, final: bool = False) -> CaptureOutcomeEnum:
        command = FlushCaptureCommand(
            session_id=SESSION, transcript_path=Path("/t.jsonl"), final=final
        )
        return (await self.flush.handle(command)).outcome


class _TrackedUnitOfWork(InMemoryCaptureUnitOfWork):
    """Counts how many units of work are open at once."""

    def __init__(self, world: _World) -> None:
        super().__init__(world.repository)
        self._world: _World = world

    async def __aenter__(self) -> Self:
        self._world.open_units += 1
        self._world.most_open_units = max(self._world.most_open_units, self._world.open_units)
        return self

    async def __aexit__(self, *exc: object) -> None:
        self._world.open_units -= 1
        await self.rollback()


async def test_everything_is_off_until_switched_on() -> None:
    world = _World()

    assert await world.commit() is CaptureOutcomeEnum.NOT_OPTED_IN
    assert await world.stop() is CaptureOutcomeEnum.NOT_OPTED_IN
    assert world.journal.outcomes() == []  # quiet outcomes are not journaled
    status = await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    assert (status.enabled, status.pending_commits) == (False, 0)


async def test_enable_record_and_status() -> None:
    world = _World()
    await world.on(CaptureModeEnum.DRY_RUN)

    assert await world.commit() is CaptureOutcomeEnum.MARKED
    assert await world.hook() is CaptureOutcomeEnum.NO_NEW_COMMIT  # HEAD did not move

    status = await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    assert (status.enabled, status.mode, status.pending_commits, status.pending_lines) == (
        True,
        "dry-run",
        1,
        25,
    )
    assert world.journal.outcomes() == ["enabled", "marked", "no_new_commit"]


async def test_a_commit_outside_a_repository_is_reported() -> None:
    world = _World()
    await world.on()
    world.vcs.location = None

    assert await world.commit() is CaptureOutcomeEnum.NOT_IN_REPO


async def test_flush_publishes_one_brief_for_all_pending_commits_and_moves_the_cursor() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40, files=1, lines=10)
    await world.commit("b" * 40, files=1, lines=10)

    assert await world.stop() is CaptureOutcomeEnum.HANDED_OVER

    brief = world.live.briefs[0]
    assert [commit.sha for commit in brief.commits] == ["a" * 40, "b" * 40]
    assert (brief.repository, brief.repository_path, brief.branch, brief.head) == (
        "demo",
        "/work/demo",
        "main",
        "b" * 40,
    )
    assert brief.goal == "speed up login"
    assert brief.diff_stat == ("aaaaaaaa | 3 +++", "bbbbbbbb | 3 +++")
    assert await world.stop() is CaptureOutcomeEnum.NO_PENDING
    assert world.transcripts.offsets == [0]
    run = (await world.runs.handle(ListCaptureRunsQuery(session_id=SESSION))).runs[-1]
    assert (run.outcome, run.reference) == ("handed_over", "/briefs/1.json")


async def test_dry_run_mode_uses_the_dry_run_publisher() -> None:
    world = _World()
    await world.on(CaptureModeEnum.DRY_RUN)
    await world.commit()

    await world.stop()

    assert (len(world.dry.briefs), len(world.live.briefs)) == (1, 0)


async def test_debounce_keeps_work_pending_and_the_final_flush_ignores_it() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40)
    await world.stop()
    await world.commit("b" * 40)
    world.clock.current = START + timedelta(seconds=10)

    assert await world.stop() is CaptureOutcomeEnum.DEBOUNCED
    assert await world.stop(final=True) is CaptureOutcomeEnum.HANDED_OVER
    assert world.transcripts.offsets == [0, 100]


async def test_trivial_work_stays_pending_at_stop_and_is_dropped_at_session_end() -> None:
    world = _World(min_files=3, min_lines=50)
    await world.on()
    await world.commit("a" * 40, files=1, lines=1)

    assert await world.stop() is CaptureOutcomeEnum.TRIVIAL
    assert (
        await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    ).pending_commits == 1
    assert await world.stop(final=True) is CaptureOutcomeEnum.TRIVIAL_DROPPED
    assert (
        await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    ).pending_commits == 0


async def test_small_commits_add_up_to_a_significant_change() -> None:
    world = _World(min_files=3, min_lines=50)
    await world.on()
    for sha in ("a", "b", "c"):
        await world.commit(sha * 40, files=1, lines=1)

    assert await world.stop() is CaptureOutcomeEnum.HANDED_OVER


@pytest.mark.parametrize(
    ("snapshot", "expected"),
    [
        (None, CaptureOutcomeEnum.TRANSCRIPT_UNREADABLE),
        (
            TranscriptSnapshotDto(end_offset=5, has_real_work=False, goal="", excerpt=""),
            CaptureOutcomeEnum.NO_REAL_WORK,
        ),
    ],
)
async def test_the_transcript_must_be_readable_and_show_real_work(
    snapshot: TranscriptSnapshotDto | None, expected: CaptureOutcomeEnum
) -> None:
    world = _World()
    world.transcripts.snapshot = snapshot
    await world.on()
    await world.commit()

    assert await world.stop() is expected
    assert world.live.briefs == []


async def test_a_hand_over_that_cannot_start_is_retried_once_then_abandoned() -> None:
    world = _World(fail=True)
    await world.on()
    await world.commit()

    assert await world.stop() is CaptureOutcomeEnum.HANDOVER_FAILED
    assert await world.stop() is CaptureOutcomeEnum.HANDOVER_ABANDONED
    assert await world.stop() is CaptureOutcomeEnum.NO_PENDING


async def test_disable_stops_capture_and_trace_mode_journals_quiet_outcomes() -> None:
    world = _World(trace=True)
    await world.on()
    await world.disable.handle(DisableCaptureCommand(session_id=SESSION))

    assert await world.commit() is CaptureOutcomeEnum.NOT_OPTED_IN
    assert world.journal.outcomes() == ["enabled", "disabled", "not_opted_in"]
    status = await world.disable.handle(DisableCaptureCommand(session_id="never-on"))
    assert status.enabled is False


# --- idempotent enable and --parent (CVG-003) ---

WORKTREE = Path("/work/demo-feature")


async def test_a_repeat_enable_is_quiet_and_keeps_pending_work_and_the_cursor() -> None:
    world = _World()
    await world.on(CaptureModeEnum.DRY_RUN)
    await world.commit("a" * 40)
    await world.stop()
    await world.commit("b" * 40)
    before = await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))

    await world.on(None)

    after = await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    assert after == before
    assert (after.mode, after.pending_commits, after.last_handover_at is not None) == (
        "dry-run",
        1,
        True,
    )
    assert world.journal.outcomes().count("enabled") == 1  # the repeat is not journaled


async def test_an_explicit_other_mode_on_a_repeat_call_changes_the_mode() -> None:
    world = _World()
    await world.on(CaptureModeEnum.DRY_RUN)

    await world.on(CaptureModeEnum.LIVE)

    status = await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    assert status.mode == "live"
    assert world.journal.outcomes() == ["enabled", "enabled"]


async def test_the_repeat_is_journaled_in_trace_mode() -> None:
    world = _World(trace=True)
    await world.on()

    await world.on(None)

    assert world.journal.outcomes() == ["enabled", "already_enabled"]


async def test_a_session_that_predates_repository_ids_adopts_one_without_losing_pending() -> None:
    world = _World()
    await world.on()
    world.repository.stored[SESSION].pending = (a_commit(),)  # as an older version left it

    await world.enable.handle(EnableCaptureCommand(session_id=SESSION, repo_id="demo-12345678"))

    status = await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    assert (status.repo_id, status.pending_commits) == ("demo-12345678", 1)


async def test_a_child_has_its_own_state_inherits_the_mode_and_records_its_parent() -> None:
    world = _World()
    await world.on(CaptureModeEnum.DRY_RUN)
    await world.commit()

    child = await world.enable.handle(EnableCaptureCommand(session_id="child-1", parent_id=SESSION))

    assert (child.session_id, child.enabled, child.mode, child.parent_id) == (
        "child-1",
        True,
        "dry-run",
        SESSION,
    )
    assert child.pending_commits == 0  # own pending work, not the parent's
    parent = await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    assert parent.pending_commits == 1


async def test_a_child_can_pick_its_own_mode() -> None:
    world = _World()
    await world.on(CaptureModeEnum.DRY_RUN)

    child = await world.enable.handle(
        EnableCaptureCommand(session_id="child-1", parent_id=SESSION, mode=CaptureModeEnum.LIVE)
    )

    assert child.mode == "live"


async def test_a_parent_that_was_never_switched_on_is_reported() -> None:
    world = _World()

    with pytest.raises(CaptureSessionNotFoundError):
        await world.enable.handle(EnableCaptureCommand(session_id="child-1", parent_id="ghost"))


async def test_the_parent_is_read_and_released_before_the_childs_state_opens() -> None:
    world = _World()
    await world.on()
    world.most_open_units = 0

    await world.enable.handle(EnableCaptureCommand(session_id="child-1", parent_id=SESSION))

    assert world.most_open_units == 1


# --- recording across worktrees (CVG-003) ---


async def test_a_commit_made_in_a_linked_worktree_is_recorded_with_its_branch() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, at=START - timedelta(days=3))  # main: HEAD is old
    world.vcs.set_head("b" * 40, path=WORKTREE, branch="feat/x", at=START)

    assert await world.hook() is CaptureOutcomeEnum.MARKED

    pending = world.repository.stored[SESSION].pending
    assert [(c.sha, c.branch, c.worktree) for c in pending] == [("b" * 40, "feat/x", str(WORKTREE))]
    assert world.repository.stored[SESSION].repository_path == str(REPO)


async def test_the_old_head_of_the_main_checkout_is_never_recorded() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, at=START - timedelta(days=3))

    assert await world.hook() is CaptureOutcomeEnum.NO_NEW_COMMIT
    assert world.repository.stored[SESSION].pending == ()


async def test_two_candidate_worktrees_record_nothing_and_are_journaled() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, path=REPO, at=START)
    world.vcs.set_head("b" * 40, path=WORKTREE, branch="feat/x", at=START)

    assert await world.hook() is CaptureOutcomeEnum.AMBIGUOUS_WORKTREE

    assert world.repository.stored[SESSION].pending == ()
    assert world.journal.outcomes() == ["enabled", "ambiguous_worktree"]


async def test_an_unrecorded_candidate_is_still_a_candidate_at_the_next_hook() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, path=REPO, at=START)
    world.vcs.set_head("b" * 40, path=WORKTREE, branch="feat/x", at=START)
    await world.hook()

    assert await world.hook(hint=WORKTREE) is CaptureOutcomeEnum.MARKED  # the hint settles it

    assert [c.sha for c in world.repository.stored[SESSION].pending] == ["b" * 40]
    # main's commit was not recorded and stays a candidate (still within the window)
    assert await world.hook(hint=REPO) is CaptureOutcomeEnum.MARKED


async def test_a_hint_inside_a_worktree_folder_picks_that_worktree() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, path=REPO, at=START)
    world.vcs.set_head("b" * 40, path=WORKTREE, branch="feat/x", at=START)

    assert await world.hook(hint=WORKTREE / "src") is CaptureOutcomeEnum.MARKED
    assert [c.worktree for c in world.repository.stored[SESSION].pending] == [str(WORKTREE)]


async def test_a_hint_that_names_no_candidate_does_not_settle_the_choice() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, path=REPO, at=START)
    world.vcs.set_head("b" * 40, path=WORKTREE, branch="feat/x", at=START)

    assert await world.hook(hint=Path("/elsewhere")) is CaptureOutcomeEnum.AMBIGUOUS_WORKTREE


async def test_the_baseline_follows_the_current_worktrees_and_drops_removed_ones() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, at=START - timedelta(days=3))
    world.vcs.set_head("b" * 40, path=WORKTREE, at=START - timedelta(days=3))
    await world.hook()
    assert set(world.repository.stored[SESSION].observed_heads) == {str(REPO), str(WORKTREE)}

    del world.vcs.heads[str(WORKTREE)]
    await world.hook()

    assert set(world.repository.stored[SESSION].observed_heads) == {str(REPO)}


async def test_a_commit_older_than_the_window_is_not_taken_for_the_one_that_just_ran() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, at=START - timedelta(seconds=300))

    assert await world.hook() is CaptureOutcomeEnum.NO_NEW_COMMIT


# --- flush and runs across worktrees and sub-agents (CVG-003) ---


async def test_the_brief_takes_repository_path_and_branch_from_the_recorded_commit() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, at=START - timedelta(days=3))
    world.vcs.set_head("b" * 40, path=WORKTREE, branch="feat/x", at=START)
    await world.hook()

    assert await world.stop() is CaptureOutcomeEnum.HANDED_OVER

    brief = world.live.briefs[0]
    assert (brief.repository, brief.repository_path, brief.branch) == (
        "demo",  # the main folder name, not "demo-feature"
        str(REPO),
        "feat/x",
    )
    assert brief.session_label == SESSION[:8]


async def test_a_pending_commit_recorded_before_branches_were_kept_falls_back_to_the_vcs_branch() -> (
    None
):
    world = _World()
    await world.on()
    world.repository.stored[SESSION].pending = (
        a_commit(),
    )  # no branch, as an older version left it
    world.repository.stored[SESSION].repository_path = str(REPO)

    await world.stop()

    assert world.live.briefs[0].branch == "main"


async def test_runs_can_merge_the_journals_of_the_child_sessions() -> None:
    world = _World()
    await world.on()
    await world.enable.handle(EnableCaptureCommand(session_id="child-1", parent_id=SESSION))
    await world.enable.handle(EnableCaptureCommand(session_id="child-2", parent_id="child-1"))
    world.clock.current = START + timedelta(seconds=5)
    await world.journal.append(
        SessionId(value="child-1"), CaptureRunDto(at="2026-10-30T12:00:05+00:00", outcome="marked")
    )

    own = await world.runs.handle(ListCaptureRunsQuery(session_id=SESSION))
    merged = await world.runs.handle(
        ListCaptureRunsQuery(session_id=SESSION, include_children=True)
    )

    assert (own.children, [run.session_id for run in own.runs]) == ((), [SESSION])
    assert merged.children == ("child-1", "child-2")  # grandchildren included
    assert {run.session_id for run in merged.runs} == {SESSION, "child-1", "child-2"}
    assert [run.at for run in merged.runs] == sorted(run.at for run in merged.runs)


async def test_a_cyclic_parent_chain_does_not_loop_forever() -> None:
    world = _World()
    await world.on()
    await world.enable.handle(EnableCaptureCommand(session_id="child-1", parent_id=SESSION))
    world.repository.stored[SESSION].parent_id = "child-1"  # a corrupt file

    merged = await world.runs.handle(
        ListCaptureRunsQuery(session_id=SESSION, include_children=True)
    )

    assert merged.children == ("child-1",)


# --- the repository registry is written by the commands, never by a query (CVG-003) ---


async def test_enable_registers_the_repository_it_was_given() -> None:
    world = _World()

    await world.enable.handle(
        EnableCaptureCommand(session_id=SESSION, repo_id="demo-12345678", repository_path=str(REPO))
    )
    await world.enable.handle(EnableCaptureCommand(session_id="other"))  # no repository known

    assert world.registry.registered == [("demo-12345678", REPO)]


async def test_a_failing_parent_check_registers_nothing() -> None:
    world = _World()

    with pytest.raises(CaptureSessionNotFoundError):
        await world.enable.handle(
            EnableCaptureCommand(
                session_id="child",
                parent_id="ghost",
                repo_id="demo-12345678",
                repository_path=str(REPO),
            )
        )

    assert world.registry.registered == []


async def test_record_commit_registers_the_repository_only_for_an_opted_in_session() -> None:
    world = _World()
    assert await world.commit() is CaptureOutcomeEnum.NOT_OPTED_IN
    assert world.registry.registered == []

    await world.on()
    world.vcs.set_head("b" * 40)
    await world.hook()

    assert [path for _, path in world.registry.registered] == [REPO]
    assert world.registry.registered[0][0].startswith("demo-")


# --- outcomes ---


async def test_the_same_commit_seen_in_a_second_worktree_is_already_pending_and_quiet() -> None:
    world = _World()
    await world.on()
    assert await world.commit("a" * 40) is CaptureOutcomeEnum.MARKED

    world.vcs.set_head("a" * 40, path=WORKTREE, branch="feat/x")  # a new worktree, same commit

    assert await world.hook() is CaptureOutcomeEnum.ALREADY_PENDING
    assert CaptureOutcomeEnum.ALREADY_PENDING.is_quiet
    assert world.journal.outcomes() == ["enabled", "marked"]  # a repeat is not journaled
    assert len(world.repository.stored[SESSION].pending) == 1


async def test_a_journal_entry_written_with_the_old_already_pending_outcome_is_still_listed() -> (
    None
):
    world = _World()
    await world.on()
    await world.journal.append(
        SessionId(value=SESSION),
        CaptureRunDto(at="2026-10-30T12:00:05+00:00", outcome="already_pending"),
    )

    runs = await world.runs.handle(ListCaptureRunsQuery(session_id=SESSION))

    assert [run.outcome for run in runs.runs] == ["enabled", "already_pending"]


# --- recording a range, whatever the tool (state-based capture) ---


def _shas(world: _World) -> list[str]:
    return [commit.sha for commit in world.repository.stored[SESSION].pending]


async def test_the_post_tool_use_path_records_the_whole_range_oldest_first() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40)  # seeds the baseline and records a
    world.vcs.set_head("b" * 40)
    world.vcs.set_head("c" * 40)

    assert await world.hook() is CaptureOutcomeEnum.MARKED

    assert _shas(world) == ["a" * 40, "b" * 40, "c" * 40]
    assert world.repository.stored[SESSION].observed_heads[str(REPO)] == "c" * 40


async def test_a_stop_hours_after_the_commit_still_records_it_with_a_baseline() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40)
    world.vcs.set_head("b" * 40, at=START - timedelta(hours=5))

    assert await world.sweep() is CaptureOutcomeEnum.MARKED

    assert _shas(world) == ["a" * 40, "b" * 40]


async def test_a_sweep_without_a_baseline_records_head_inside_the_window() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, at=START - timedelta(seconds=30), subject="feat: fresh")

    assert await world.sweep() is CaptureOutcomeEnum.MARKED

    assert _shas(world) == ["a" * 40]
    assert world.journal.entries[SESSION][-1].detail == "1 commit(s): feat: fresh"


async def test_a_sweep_without_a_baseline_outside_the_window_seeds_and_records_nothing() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, at=START - timedelta(days=3))

    assert await world.sweep() is CaptureOutcomeEnum.NO_NEW_COMMIT

    session = world.repository.stored[SESSION]
    assert session.pending == ()
    assert session.observed_heads == {str(REPO): "a" * 40}
    assert world.journal.outcomes() == ["enabled"]  # nothing new at a Stop is not journaled


async def test_two_worktrees_with_baselines_are_both_recorded_without_a_hint() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, path=REPO, at=START - timedelta(days=3))
    world.vcs.set_head("b" * 40, path=WORKTREE, branch="feat/x", at=START - timedelta(days=3))
    await world.sweep()  # seeds both baselines
    world.vcs.set_head("c" * 40, path=REPO)
    world.vcs.set_head("d" * 40, path=WORKTREE, branch="feat/x")

    assert await world.sweep() is CaptureOutcomeEnum.MARKED

    assert sorted(_shas(world)) == ["c" * 40, "d" * 40]


async def test_two_baseline_less_candidates_are_ambiguous_and_hold_the_baseline() -> None:
    world = _World()
    await world.on()
    world.vcs.set_head("a" * 40, path=REPO, at=START)
    world.vcs.set_head("b" * 40, path=WORKTREE, branch="feat/x", at=START)

    assert await world.sweep() is CaptureOutcomeEnum.AMBIGUOUS_WORKTREE

    session = world.repository.stored.get(SESSION)
    assert session is not None
    assert session.pending == ()
    assert session.observed_heads == {}


async def test_the_same_sha_twice_is_recorded_once() -> None:
    world = _World()
    await world.on()
    assert await world.commit("a" * 40) is CaptureOutcomeEnum.MARKED
    world.vcs.set_head("a" * 40, path=WORKTREE, branch="feat/x")  # a new worktree, same commit

    assert await world.sweep() is CaptureOutcomeEnum.ALREADY_PENDING

    assert _shas(world) == ["a" * 40]


async def test_a_commit_already_pending_is_not_added_again_by_the_range() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40)
    world.repository.stored[SESSION].observed_heads = {}  # the baseline was lost
    world.vcs.set_head("a" * 40, at=START)

    assert await world.sweep() is CaptureOutcomeEnum.ALREADY_PENDING
    assert _shas(world) == ["a" * 40]


async def test_a_head_that_is_not_a_descendant_of_the_baseline_moves_the_baseline_only() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40)
    world.vcs.set_head("z" * 40, parent=None)  # an unrelated line: neither ahead nor behind

    assert await world.sweep() is CaptureOutcomeEnum.NO_NEW_COMMIT

    session = world.repository.stored[SESSION]
    assert _shas(world) == ["a" * 40]
    assert session.observed_heads[str(REPO)] == "z" * 40


async def test_a_sweep_is_not_opted_in_for_a_session_that_is_off() -> None:
    world = _World()

    assert await world.sweep() is CaptureOutcomeEnum.NOT_OPTED_IN


async def test_a_sweep_outside_a_repository_is_not_in_repo() -> None:
    world = _World()
    await world.on()
    world.vcs.location = None

    assert await world.sweep() is CaptureOutcomeEnum.NOT_IN_REPO


# --- rewrite safety: reset, amend, rebase, force-push ---

_ROOT = "9" * 40


async def _pending_after_commits(world: _World, patches: dict[str, str]) -> None:
    """Record one commit per sha (oldest first) with the given patch ids, on a fresh baseline."""
    await world.on()
    for sha, patch in patches.items():
        world.vcs.set_head(sha, patch_id=patch)
        await world.hook()


async def test_an_amend_before_flush_replaces_the_pending_commit_by_its_twin() -> None:
    world = _World()
    await _pending_after_commits(world, {"a" * 40: "p1"})
    world.vcs.set_head("f" * 40, parent=None, patch_id="p1", subject="feat: amended")
    world.vcs.gone.add("a" * 40)

    assert await world.sweep() is CaptureOutcomeEnum.NO_NEW_COMMIT

    session = world.repository.stored[SESSION]
    assert _shas(world) == ["f" * 40]
    assert session.pending[0].stat_lines  # the old stat travels when the twin has none
    assert session.observed_heads == {str(REPO): "f" * 40}
    last = world.journal.entries[SESSION][-1]
    assert last.outcome == "history_rewritten"
    assert last.detail == f"1 rewritten, 0 superseded, 0 dropped, baseline reset ({REPO})"


async def test_the_post_tool_use_path_reconciles_too() -> None:
    world = _World()
    await _pending_after_commits(world, {"a" * 40: "p1"})
    world.vcs.set_head("f" * 40, parent=None, patch_id="p1")
    world.vcs.gone.add("a" * 40)

    await world.hook()

    assert _shas(world) == ["f" * 40]
    assert world.journal.outcomes()[-2:] == ["history_rewritten", "no_new_commit"]


async def test_a_rebase_before_flush_keeps_the_twins_and_supersedes_the_dropped_commit() -> None:
    world = _World()
    await _pending_after_commits(world, {"a" * 40: "pa", "b" * 40: "pb", "c" * 40: "pc"})
    world.vcs.set_head(_ROOT, parent=None, patch_id="px")  # the new base
    world.vcs.set_head("1" * 40, parent=_ROOT, patch_id="pa")
    world.vcs.set_head("2" * 40, patch_id="pb")
    world.vcs.gone |= {"a" * 40, "b" * 40, "c" * 40}

    await world.sweep()

    session = world.repository.stored[SESSION]
    assert _shas(world) == ["1" * 40, "2" * 40]  # the new base is not ours, `c` was dropped
    assert session.observed_heads == {str(REPO): "2" * 40}
    detail = world.journal.entries[SESSION][-1].detail
    assert detail == f"2 rewritten, 1 superseded, 0 dropped, baseline reset ({REPO})"
    events = [type(event).__name__ for event in session.collect_events()]
    assert "PendingSuperseded" in events


async def test_a_reset_hard_resets_the_baseline_records_nothing_and_drops_unreachable_pending() -> (
    None
):
    world = _World()
    world.vcs.set_head(_ROOT, parent=None, at=START - timedelta(days=3))
    await world.on()
    await world.sweep()  # seeds the baseline at the root
    await _commit_and_hook(world, "1" * 40, "pa")
    await _commit_and_hook(world, "2" * 40, "pb")
    world.vcs.move_head(_ROOT)
    world.vcs.gone |= {"1" * 40, "2" * 40}

    assert await world.sweep() is CaptureOutcomeEnum.NO_NEW_COMMIT

    session = world.repository.stored[SESSION]
    assert session.pending == ()
    assert session.observed_heads == {str(REPO): _ROOT}
    last = world.journal.entries[SESSION][-1]
    assert (last.outcome, last.detail) == (
        "history_rewritten",
        f"0 rewritten, 0 superseded, 2 dropped, baseline reset ({REPO})",
    )


async def test_a_reset_keeps_the_pending_commits_that_are_still_reachable() -> None:
    world = _World()
    world.vcs.set_head(_ROOT, parent=None, at=START - timedelta(days=3))
    await world.on()
    await world.sweep()
    await _commit_and_hook(world, "1" * 40, "pa")
    await _commit_and_hook(world, "2" * 40, "pb")
    world.vcs.move_head("1" * 40)
    world.vcs.gone.add("2" * 40)

    await world.sweep()

    assert _shas(world) == ["1" * 40]
    assert world.repository.stored[SESSION].observed_heads == {str(REPO): "1" * 40}


async def test_a_force_pushed_baseline_moves_and_nothing_on_the_new_line_is_recorded() -> None:
    world = _World()
    await _pending_after_commits(world, {"a" * 40: "pa"})
    world.vcs.set_head("z" * 40, parent=None, patch_id="pz")  # reachable pending stays

    assert await world.sweep() is CaptureOutcomeEnum.NO_NEW_COMMIT

    session = world.repository.stored[SESSION]
    assert _shas(world) == ["a" * 40]
    assert session.observed_heads == {str(REPO): "z" * 40}
    detail = world.journal.entries[SESSION][-1].detail
    assert detail == f"0 rewritten, 0 superseded, 0 dropped, baseline reset ({REPO})"


async def test_an_advance_with_everything_reachable_journals_no_rewrite() -> None:
    world = _World()
    await _pending_after_commits(world, {"a" * 40: "pa"})
    world.vcs.set_head("b" * 40, patch_id="pb")

    assert await world.sweep() is CaptureOutcomeEnum.MARKED

    assert "history_rewritten" not in world.journal.outcomes()


async def test_capture_runs_lists_the_history_rewritten_entry() -> None:
    world = _World()
    await _pending_after_commits(world, {"a" * 40: "p1"})
    world.vcs.set_head("f" * 40, parent=None, patch_id="p1")
    world.vcs.gone.add("a" * 40)
    await world.sweep()

    runs = (await world.runs.handle(ListCaptureRunsQuery(session_id=SESSION))).runs

    assert runs[-1].outcome == "history_rewritten"
    assert not CaptureOutcomeEnum.HISTORY_REWRITTEN.is_quiet


async def test_the_brief_carries_captured_stat_and_patch_ids_and_reads_no_stat_from_git() -> None:
    world = _World()
    await _pending_after_commits(world, {"a" * 40: "pa", "b" * 40: "pb"})
    session = world.repository.stored[SESSION]
    lines = tuple(f"f{i}.py | 2 +-" for i in range(10))
    session.pending = (
        session.pending[0].model_copy(update={"stat_lines": lines}),
        session.pending[1].model_copy(
            update={"stat_lines": (*lines, *(f"g{i}.py | 1 +" for i in range(10)))}
        ),
    )

    assert await world.stop() is CaptureOutcomeEnum.HANDED_OVER

    brief = world.live.briefs[0]
    assert [commit.patch_id for commit in brief.commits] == ["pa", "pb"]
    assert [commit.branch for commit in brief.commits] == [brief.branch, brief.branch]
    assert brief.branch
    assert brief.diff_stat == (
        *lines,
        *(f"g{i}.py | 1 +" for i in range(5)),
    )  # unique, capped at 15
    assert not hasattr(world.vcs, "stat_lines")  # the port no longer offers one


async def _commit_and_hook(world: _World, sha: str, patch_id: str) -> None:
    world.vcs.set_head(sha, patch_id=patch_id)
    await world.hook()


# --- auto-enable ---


async def test_auto_enable_creates_a_live_session_records_and_journals_enabled_auto() -> None:
    world = _World(auto_enable=True)

    assert await world.commit() is CaptureOutcomeEnum.MARKED

    status = await world.status.handle(GetCaptureStatusQuery(session_id=SESSION))
    assert (status.enabled, status.mode, status.pending_commits) == (True, "live", 1)
    assert world.journal.outcomes() == ["enabled", "marked"]
    assert world.journal.entries[SESSION][0].detail == "auto, live"


async def test_auto_enable_also_applies_to_the_stop_sweep() -> None:
    world = _World(auto_enable=True)
    world.vcs.set_head("a" * 40, at=world.clock.now())

    assert await world.sweep() is CaptureOutcomeEnum.MARKED
    assert world.journal.outcomes()[0] == "enabled"


async def test_auto_enable_off_leaves_an_unknown_session_not_opted_in_and_creates_nothing() -> None:
    world = _World(auto_enable=False)

    assert await world.commit() is CaptureOutcomeEnum.NOT_OPTED_IN
    assert await world.sweep() is CaptureOutcomeEnum.NOT_OPTED_IN
    assert world.repository.stored == {}
    assert world.journal.outcomes() == []


async def test_auto_enable_outside_a_repository_creates_nothing() -> None:
    world = _World(auto_enable=True)
    world.vcs.location = None

    assert await world.commit() is CaptureOutcomeEnum.NOT_IN_REPO
    assert await world.sweep() is CaptureOutcomeEnum.NOT_IN_REPO
    assert world.repository.stored == {}


async def test_a_session_switched_off_explicitly_stays_off_despite_auto_enable() -> None:
    world = _World(auto_enable=True)
    await world.on()
    await world.disable.handle(DisableCaptureCommand(session_id=SESSION))

    assert await world.commit() is CaptureOutcomeEnum.NOT_OPTED_IN


async def test_capture_off_on_a_never_created_session_persists_it_switched_off() -> None:
    world = _World(auto_enable=True)
    await world.disable.handle(DisableCaptureCommand(session_id=SESSION))

    assert world.repository.stored[SESSION].enabled is False
    assert await world.commit() is CaptureOutcomeEnum.NOT_OPTED_IN


async def test_an_advance_whose_range_comes_back_empty_holds_the_baseline() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40)
    world.vcs.set_head("b" * 40)
    world.vcs.range_fails = True  # git failed, or only merge commits: nothing could be read

    assert await world.sweep() is CaptureOutcomeEnum.NO_NEW_COMMIT

    session = world.repository.stored[SESSION]
    assert _shas(world) == ["a" * 40]
    assert session.observed_heads[str(REPO)] == "a" * 40

    world.vcs.range_fails = False
    assert await world.sweep() is CaptureOutcomeEnum.MARKED
    assert _shas(world) == ["a" * 40, "b" * 40]


async def test_unknown_ancestry_leaves_the_baseline_and_records_nothing() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40)
    world.vcs.set_head("b" * 40)
    world.vcs.ancestry_fails = True

    assert await world.sweep() is CaptureOutcomeEnum.NO_NEW_COMMIT

    session = world.repository.stored[SESSION]
    assert _shas(world) == ["a" * 40]
    assert session.observed_heads[str(REPO)] == "a" * 40
    assert "history_rewritten" not in world.journal.outcomes()


async def test_a_range_cut_at_the_limit_says_so_in_the_detail() -> None:
    world = _World()
    await world.on()
    await world.commit("a" * 40)
    for index in range(MAX_RANGE_COMMITS + 2):
        world.vcs.set_head(f"{index + 1:040x}")
    world.vcs.range_limit = MAX_RANGE_COMMITS

    await world.sweep()

    detail = world.journal.entries[SESSION][-1].detail
    assert detail.endswith(f"(range truncated to {MAX_RANGE_COMMITS} newest)")
