"""`HistoryReconciler`, `HeadMovementEnum` and `CaptureSession.reconcile_pending`."""

import pytest
from tests.support.capture_support import START, a_commit

from noesis.bounded_context.capture.domain.entities import CaptureSession, PendingSuperseded
from noesis.bounded_context.capture.domain.services import HistoryReconciler
from noesis.bounded_context.capture.domain.value_objects import (
    CommitRecord,
    HeadMovementEnum,
    Resolution,
    SessionId,
)

pytestmark = pytest.mark.unit


def _commit(sha: str, patch_id: str | None, *stat: str) -> CommitRecord:
    return a_commit(sha).model_copy(update={"patch_id": patch_id, "stat_lines": stat})


@pytest.mark.parametrize(
    ("ahead", "behind", "expected"),
    [
        (True, True, HeadMovementEnum.UNCHANGED),
        (True, False, HeadMovementEnum.ADVANCED),
        (False, True, HeadMovementEnum.BEHIND),
        (False, False, HeadMovementEnum.DIVERGED),
    ],
)
def test_head_movement_is_classified_from_the_two_ancestry_facts(
    ahead: bool, behind: bool, expected: HeadMovementEnum
) -> None:
    assert HeadMovementEnum.of(ahead=ahead, behind=behind) is expected


def test_reachable_pending_commits_are_kept_untouched() -> None:
    pending = (_commit("a", "p1"), _commit("b", "p2"))

    resolution = HistoryReconciler().resolve(pending, {"a", "b"}, {})

    assert resolution == Resolution(kept=pending)
    assert not resolution.changed


def test_an_amend_replaces_the_commit_by_its_twin_keeping_the_old_stat_when_the_twin_has_none() -> (
    None
):
    old = _commit("a", "p1", "x.py | 1 +").model_copy(update={"worktree": "/w", "branch": "main"})
    twin = _commit("z", "p1")

    resolution = HistoryReconciler().resolve((old,), set(), {"p1": twin})

    assert resolution.replaced == {"a": "z"}
    assert resolution.superseded == ()
    (kept,) = resolution.kept
    assert (kept.sha, kept.stat_lines, kept.worktree, kept.branch) == (
        "z",
        ("x.py | 1 +",),
        "/w",
        "main",
    )


def test_a_twin_with_its_own_stat_keeps_it() -> None:
    resolution = HistoryReconciler().resolve(
        (_commit("a", "p1", "old"),), set(), {"p1": _commit("z", "p1", "new")}
    )

    assert resolution.kept[0].stat_lines == ("new",)


def test_a_rebase_keeps_order_and_supersedes_the_dropped_commit() -> None:
    pending = (_commit("a", "p1"), _commit("b", "p2"), _commit("c", "p3"))
    twins = {"p1": _commit("a2", "p1"), "p3": _commit("c2", "p3")}

    resolution = HistoryReconciler().resolve(pending, set(), twins)

    assert [commit.sha for commit in resolution.kept] == ["a2", "c2"]
    assert resolution.replaced == {"a": "a2", "c": "c2"}
    assert resolution.superseded == ("b",)


def test_a_commit_without_patch_id_cannot_find_a_twin() -> None:
    resolution = HistoryReconciler().resolve(
        (_commit("a", None),), set(), {"p1": _commit("z", "p1")}
    )

    assert resolution.kept == ()
    assert resolution.superseded == ("a",)


def test_a_reachable_commit_is_not_replaced_even_when_a_twin_exists() -> None:
    pending = (_commit("a", "p1"),)

    resolution = HistoryReconciler().resolve(pending, {"a"}, {"p1": _commit("z", "p1")})

    assert resolution.kept == pending


def test_a_twin_already_pending_is_not_added_twice() -> None:
    pending = (_commit("z", "p1"), _commit("a", "p1"))

    resolution = HistoryReconciler().resolve(pending, {"z"}, {"p1": _commit("z", "p1")})

    assert [commit.sha for commit in resolution.kept] == ["z"]
    assert resolution.replaced == {"a": "z"}


def test_the_session_applies_a_resolution_and_records_an_event() -> None:
    session = CaptureSession.create(SessionId(value="s"), now=START)
    session.enable(None, now=START)
    session.pending = (_commit("a", "p1"), _commit("b", "p2"))
    resolution = HistoryReconciler().resolve(session.pending, {"b"}, {"p1": _commit("z", "p1")})

    assert session.reconcile_pending(resolution, now=START) is True

    assert [commit.sha for commit in session.pending] == ["z", "b"]
    (event,) = (e for e in session.collect_events() if isinstance(e, PendingSuperseded))
    assert event.payload == {"replaced": {"a": "z"}, "superseded": []}


def test_an_unchanged_resolution_leaves_the_session_alone() -> None:
    session = CaptureSession.create(SessionId(value="s"), now=START)
    session.pending = (_commit("a", "p1"),)

    assert session.reconcile_pending(Resolution(kept=session.pending), now=START) is False
    assert session.collect_events() == []


def test_a_resolution_cannot_be_mutated_through_replaced() -> None:
    source = {"a": "z"}
    resolution = Resolution(replaced=source)
    source["b"] = "y"

    assert resolution.replaced == {"a": "z"}
    with pytest.raises(TypeError):
        resolution.replaced["c"] = "x"  # type: ignore[index]
