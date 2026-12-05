"""`GitCliVcsReaderAdapter` range, ancestry, reachability and patch-id questions on real repos."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.support.capture_support import (
    FixedClock,
    InMemoryCaptureSessionRepository,
    InMemoryCaptureUnitOfWork,
    InMemoryJournal,
    RecordingRepoRegistry,
)
from tests.support.git_support import commit, git, init_repo, isolate_git

from noesis.bounded_context.capture.application.dtos import CaptureOutcomeEnum
from noesis.bounded_context.capture.application.handlers.commands import (
    RecordNewCommitsCommand,
    RecordNewCommitsHandler,
)
from noesis.bounded_context.capture.application.ports.vcs import MAX_RANGE_COMMITS
from noesis.bounded_context.capture.application.services.journaling import (
    CaptureJournalRecorder,
)
from noesis.bounded_context.capture.application.services.provisioning import SessionProvisioner
from noesis.bounded_context.capture.application.services.recording import CommitRangeRecorder
from noesis.bounded_context.capture.domain.entities import CaptureSession
from noesis.bounded_context.capture.domain.specifications import (
    NewCommitCandidateSpecification,
)
from noesis.bounded_context.capture.domain.value_objects import CommitRecord, SessionId
from noesis.bounded_context.capture.infrastructure.outbound.vcs import GitCliVcsReaderAdapter
from noesis.core.git_root import repository_name

pytestmark = pytest.mark.integration


def _vcs() -> GitCliVcsReaderAdapter:
    return GitCliVcsReaderAdapter(repository_name=repository_name)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    isolate_git(monkeypatch)
    return init_repo(tmp_path / "repo")


async def test_commits_since_lists_the_range_oldest_first_with_size_stat_and_patch_id(
    repo: Path,
) -> None:
    base: str = git(repo, "rev-parse", "HEAD")
    first: str = commit(repo, "a.py")
    second: str = commit(repo, "b.py")

    records: list[CommitRecord] = await _vcs().commits_since(repo, base)

    assert [record.sha for record in records] == [first, second]
    assert [record.subject for record in records] == ["a.py", "b.py"]
    assert all(record.size.files == 1 for record in records)
    assert any("a.py" in line for line in records[0].stat_lines)
    assert all(record.patch_id for record in records)


async def test_commits_since_has_no_range_without_or_with_an_unknown_baseline(repo: Path) -> None:
    commit(repo, "a.py")

    assert await _vcs().commits_since(repo, None) == []
    assert await _vcs().commits_since(repo, "f" * 40) == []
    assert await _vcs().commits_since(repo, git(repo, "rev-parse", "HEAD")) == []


async def test_commits_since_skips_merges_and_the_side_branch_commits(repo: Path) -> None:
    base: str = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "-b", "side")
    commit(repo, "side.py")
    git(repo, "checkout", "-q", "main")
    mainline: str = commit(repo, "main.py")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge side", "side")

    records: list[CommitRecord] = await _vcs().commits_since(repo, base)

    assert [record.sha for record in records] == [mainline]


async def test_commits_since_keeps_only_the_newest_commits_still_oldest_first(
    repo: Path,
) -> None:
    base: str = git(repo, "rev-parse", "HEAD")
    shas: list[str] = [commit(repo, f"f{index}.py") for index in range(MAX_RANGE_COMMITS + 3)]

    records: list[CommitRecord] = await _vcs().commits_since(repo, base)

    assert [record.sha for record in records] == shas[-MAX_RANGE_COMMITS:]


async def test_is_ancestor_tells_ancestry_from_divergence_and_unknown_commits(repo: Path) -> None:
    base: str = git(repo, "rev-parse", "HEAD")
    head: str = commit(repo, "a.py")

    assert await _vcs().is_ancestor(repo, base, head) is True
    assert await _vcs().is_ancestor(repo, head, base) is False
    assert await _vcs().is_ancestor(repo, "f" * 40, head) is False


async def test_reachable_drops_an_amended_away_commit_and_a_deleted_branch(repo: Path) -> None:
    old: str = commit(repo, "a.py")
    git(repo, "commit", "-q", "--amend", "-m", "reworded")
    new: str = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "-b", "topic")
    on_topic: str = commit(repo, "t.py")
    git(repo, "checkout", "-q", "main")

    assert await _vcs().reachable(repo, [old, new, on_topic]) == {new, on_topic}

    git(repo, "branch", "-q", "-D", "topic")

    assert await _vcs().reachable(repo, [old, new, on_topic]) == {new}
    assert await _vcs().reachable(repo, []) == set()


async def test_patch_ids_survive_a_message_amend_and_a_rebased_cherry_pick(repo: Path) -> None:
    original: str = commit(repo, "a.py")
    before: dict[str, str] = await _vcs().patch_ids(repo, [original])
    git(repo, "commit", "-q", "--amend", "-m", "other message")
    amended: str = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "-b", "other", "HEAD~1")
    commit(repo, "unrelated.py")
    git(repo, "cherry-pick", amended)
    picked: str = git(repo, "rev-parse", "HEAD")

    after: dict[str, str] = await _vcs().patch_ids(repo, [amended, picked])

    assert len({before[original], after[amended], after[picked]}) == 1
    assert amended != original != picked


async def test_patch_ids_omit_merges_and_empty_commits(repo: Path) -> None:
    git(repo, "checkout", "-q", "-b", "side")
    commit(repo, "side.py")
    git(repo, "checkout", "-q", "main")
    commit(repo, "main.py")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge side", "side")
    merge: str = git(repo, "rev-parse", "HEAD")
    git(repo, "commit", "-q", "--allow-empty", "-m", "empty")
    empty: str = git(repo, "rev-parse", "HEAD")

    assert await _vcs().patch_ids(repo, [merge, empty]) == {}


async def test_head_commit_captures_stat_lines_and_patch_id(repo: Path) -> None:
    head: str = commit(repo, "a.py")

    record: CommitRecord | None = await _vcs().head_commit(repo)

    assert record is not None and record.sha == head
    assert any("a.py" in line for line in record.stat_lines)
    assert record.patch_id == (await _vcs().patch_ids(repo, [head]))[head]


async def test_record_new_commits_follows_an_amend_and_a_rebase_in_a_real_repository(
    repo: Path,
) -> None:
    clock = FixedClock(datetime.now(UTC))
    sessions = InMemoryCaptureSessionRepository()
    journal = InMemoryJournal()
    vcs = _vcs()
    handler = RecordNewCommitsHandler(
        uow_factory=lambda _: InMemoryCaptureUnitOfWork(sessions),
        vcs=vcs,
        clock=clock,
        recorder=CaptureJournalRecorder(journal=journal, clock=clock, trace=False),
        registry=RecordingRepoRegistry(),
        ranges=CommitRangeRecorder(vcs=vcs, candidates=NewCommitCandidateSpecification()),
        provisioner=SessionProvisioner(auto_enable=False, clock=clock),
    )
    session_id = SessionId(value="s1")
    session = CaptureSession.create(session_id, now=clock.now())
    session.enable(None, now=clock.now())
    sessions.stored["s1"] = session
    command = RecordNewCommitsCommand(session_id="s1", cwd=repo)

    await handler.handle(command)  # seeds the baseline at README's commit (inside the window)
    sessions.stored["s1"].pending = ()
    sessions.stored["s1"].observed_heads = {str(repo): git(repo, "rev-parse", "HEAD")}
    base: str = git(repo, "rev-parse", "HEAD")
    first: str = commit(repo, "one.py")
    second: str = commit(repo, "two.py")
    assert (await handler.handle(command)).outcome is CaptureOutcomeEnum.MARKED
    assert [c.sha for c in sessions.stored["s1"].pending] == [first, second]

    git(repo, "commit", "-q", "--amend", "-m", "two amended")  # amend before flush
    amended: str = git(repo, "rev-parse", "HEAD")
    await handler.handle(command)
    assert [c.sha for c in sessions.stored["s1"].pending] == [first, amended]
    assert journal.outcomes("s1")[-1] == "history_rewritten"

    git(repo, "checkout", "-q", "-b", "upstream", base)  # rebase onto a new base
    commit(repo, "upstream.py")
    git(repo, "checkout", "-q", "main")
    git(repo, "rebase", "-q", "upstream")
    await handler.handle(command)

    pending = sessions.stored["s1"].pending
    assert [c.subject for c in pending] == ["one.py", "two amended"]
    assert all(c.sha != old for c in pending for old in (first, amended))
    assert sessions.stored["s1"].observed_heads == {str(repo): git(repo, "rev-parse", "HEAD")}
