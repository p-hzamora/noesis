"""AutoApproveKnowledgeHandler over the in-memory fakes (acceptance criteria AC1..AC5, contract section 3).

The fakes are the repository's own (`tests/support/review_fakes.py`); the new read port is a
duck-typed fake in `tests/support/auto_approve_fakes.py`. Finder scores come from text overlap.
"""

from typing import Any

import pytest
from pydantic import ValidationError
from tests.support.auto_approve_fakes import (
    CLEAN_1,
    CLEAN_2,
    CLEAN_3,
    CLEAN_4,
    CLEAN_5,
    HANDLER,
    INVOKER_TEXT,
    AutoApproveWorld,
    ScriptedFinder,
    by_id,
    command,
    load,
    make_world,
    triples,
)
from tests.support.knowledge_commands import revise_command
from tests.support.review_fakes import RecordingUowFactory, force_status, seed_assertion

from noesis.bounded_context.knowledge.domain.value_objects import (
    AssertionPredicateEnum,
    Key,
    RecordId,
    RecordStatusEnum,
)
from noesis.exceptions import (
    GraphStoreUnavailableError,
    RevisionConflictError,
    SpaceNotFoundError,
    StoreNotInitialisedError,
)

pytestmark = pytest.mark.unit

PROPOSED, ACCEPTED = RecordStatusEnum.PROPOSED, RecordStatusEnum.ACCEPTED
CLEAN_TEXTS = (CLEAN_1, CLEAN_2, CLEAN_3, CLEAN_4, CLEAN_5)


def statuses(world: AutoApproveWorld) -> dict[str, RecordStatusEnum]:
    return {k: v.status for k, v in world.env.store.knowledge.items()}


def snapshot(world: AutoApproveWorld) -> tuple[Any, ...]:
    """Everything a write would change: statuses, commits, ledger keys, change count, decisions."""
    store = world.env.store
    return (
        statuses(world),
        store.commits,
        sorted(store.ledger),
        len(store.changes),
        {k: len(v) for k, v in store.decisions.items()},
    )


async def seed_cleans(world: AutoApproveWorld, count: int) -> list[RecordId]:
    return [await world.seed(f"c{n}", CLEAN_TEXTS[n]) for n in range(count)]


# --- the command ---------------------------------------------------------------------------------


def test_the_command_previews_by_default_and_caps_at_fifty() -> None:
    """Kind: new"""
    action = command()

    assert action.apply is False
    assert (action.limit, action.project, action.cursor) == (50, None, None)
    assert action.invoker.name == "claude"


def test_a_limit_below_one_is_rejected() -> None:
    """Kind: new"""
    cls = load(HANDLER, "AutoApproveKnowledgeCommand")

    with pytest.raises(ValidationError):
        cls(space_key=Key(value="default"), invoker=command().invoker, limit=0)


# --- preview (AC1) ---------------------------------------------------------------------------------


async def test_preview_lists_every_proposed_record_with_a_verdict_and_writes_nothing() -> None:
    """Kind: new"""
    world = await make_world()
    mixed = await world.mixed()
    factory = RecordingUowFactory(world.env.store)
    before = snapshot(world)

    result = await world.handler(factory).handle(command())

    assert snapshot(world) == before
    assert factory.commit_attempts == 0
    assert result.applied is False
    assert triples(result) == [
        (mixed.clean.value, "accept", ("clean",)),
        (mixed.duplicate.value, "skip", ("duplicate",)),
        (mixed.related.value, "revise", ("modifies_authoritative",)),
        (mixed.space_wide.value, "skip", ("scope_requires_user",)),
        (mixed.odd_subtype.value, "skip", ("subtype_not_allowed",)),
        (mixed.migrated.value, "skip", ("migrated_origin",)),
    ]
    counts = result.counts
    assert (counts.evaluated, counts.accepted, counts.skipped, counts.revise) == (6, 1, 4, 1)
    assert all(item.decision_seq is None for item in result.items)


async def test_preview_reports_the_existing_record_of_a_duplicate_and_a_revise() -> None:
    """Kind: new"""
    world = await make_world()
    mixed = await world.mixed()

    items = by_id(await world.handler().handle(command()))

    duplicate, related = items[mixed.duplicate.value], items[mixed.related.value]
    assert (duplicate.existing_id, duplicate.score) == (mixed.base.value, 1.0)
    assert related.existing_id == mixed.base.value and 0.3 <= related.score < 0.8
    assert items[mixed.clean.value].existing_id is None


async def test_a_revise_verdict_adds_next_steps_and_changes_nothing() -> None:
    """Kind: new"""
    world = await make_world()
    await world.mixed()

    result = await world.handler().handle(command(apply=True))

    assert any("consolidation propose" in step for step in result.next_steps)
    assert any("assertion propose" in step and "supersedes" in step for step in result.next_steps)


async def test_preview_and_apply_report_the_same_verdicts() -> None:
    """Kind: new"""
    preview_world, apply_world = await make_world(), await make_world()
    await preview_world.mixed()
    await apply_world.mixed()

    preview = await preview_world.handler().handle(command())
    applied = await apply_world.handler().handle(command(apply=True))

    assert triples(preview) == triples(applied)
    assert (preview.applied, applied.applied) == (False, True)
    assert preview.counts == applied.counts
    assert [i.decision_seq for i in preview.items if i.verdict == "accept"] == [None]
    assert [i.decision_seq for i in applied.items if i.verdict == "accept"] == [1]


async def test_the_in_run_guard_skips_a_twin_of_a_record_accepted_earlier_in_both_modes() -> None:
    """Kind: new. Two proposed records with the same text: the second duplicates the first, preview or apply."""
    outcomes = []
    for apply in (False, True):
        world = await make_world()
        first = await world.seed("a", CLEAN_1)
        second = await world.seed("b", CLEAN_1)

        result = await world.handler().handle(command(apply=apply))

        outcomes.append(
            [(i.id, i.verdict, i.existing_id) for i in result.items]
            == [(first.value, "accept", None), (second.value, "skip", first.value)]
        )
    assert outcomes == [True, True]


# --- apply (AC2, AC3, AC4) -------------------------------------------------------------------------


async def test_apply_accepts_only_the_clean_record_as_the_auto_approval_actor() -> None:
    """Kind: new"""
    world = await make_world()
    mixed = await world.mixed()
    store = world.env.store
    changes_before = len(store.changes)
    factory = RecordingUowFactory(store)

    result = await world.handler(factory).handle(command(apply=True))

    clean = store.knowledge[mixed.clean.value]
    decision = clean.latest_decision
    assert clean.status is ACCEPTED
    assert decision is not None
    assert (decision.seq, decision.transition, decision.pinned_revision) == (1, "accept", 1)
    assert (decision.from_status, decision.to_status) == (PROPOSED, ACCEPTED)
    assert (decision.actor.kind.value, decision.actor.name) == ("agent", "auto-approve")
    assert (decision.basis, decision.reason) == ("auto_approval", INVOKER_TEXT)
    for name in ("duplicate", "related", "space_wide", "odd_subtype", "migrated"):
        record_id = getattr(mixed, name).value
        assert store.knowledge[record_id].status is PROPOSED
        assert store.decisions.get(record_id, []) == []
    assert factory.commit_log == [[mixed.clean.value]]  # one unit of work, one record
    assert len(store.changes) == changes_before + 1
    key = (world.env.space_id.value, f"auto-approve:{mixed.clean.value}:1")
    assert store.ledger[key].command == "review.auto-approve"
    assert result.applied is True and by_id(result)[mixed.clean.value].decision_seq == 1


async def test_the_reason_names_the_invoker() -> None:
    """Kind: new"""
    world = await make_world()
    clean = await world.seed("c", CLEAN_1)
    user = load("noesis.bounded_context.knowledge.domain.value_objects", "Actor")(
        kind="user", name="pablo"
    )

    await world.handler().handle(command(apply=True, invoker=user))

    decision = world.env.store.knowledge[clean.value].latest_decision
    assert decision is not None and decision.reason == "auto-approve: clean (invoked by user pablo)"


async def test_apply_pins_the_head_revision_the_record_was_judged_at() -> None:
    """Kind: new"""
    world = await make_world()
    clean = await world.seed("c", CLEAN_1)
    await world.env.base.revise_knowledge.handle(revise_command(clean, "rv", expected=1))

    result = await world.handler().handle(command(apply=True))

    decision = world.env.store.knowledge[clean.value].latest_decision
    assert decision is not None and decision.pinned_revision == 2
    assert by_id(result)[clean.value].head_revision == 2
    assert (world.env.space_id.value, f"auto-approve:{clean.value}:2") in world.env.store.ledger


# --- idempotency (AC5) -----------------------------------------------------------------------------


async def test_a_second_apply_changes_nothing_and_rereports_the_skips() -> None:
    """Kind: new"""
    world = await make_world()
    mixed = await world.mixed()
    first = await world.handler().handle(command(apply=True))
    after_first = snapshot(world)

    second = await world.handler().handle(command(apply=True))

    assert snapshot(world) == after_first
    assert second.counts.accepted == 0
    assert mixed.clean.value not in by_id(second)
    assert [t for t in triples(first) if t[0] != mixed.clean.value] == triples(second)


async def test_a_retracted_record_is_never_selected_again() -> None:
    """Kind: new"""
    world = await make_world()
    (clean,) = await seed_cleans(world, 1)
    await world.handler().handle(command(apply=True))
    force_status(world.env, clean, RecordStatusEnum.RETRACTED)
    before = snapshot(world)

    result = await world.handler().handle(command(apply=True))

    assert result.items == () and snapshot(world) == before


async def test_an_accept_replayed_from_the_ledger_reports_the_first_decision_and_writes_nothing() -> (
    None
):
    """Kind: new. The ledger key exists but the record is proposed again: the entry is found, not rewritten."""
    world = await make_world()
    (clean,) = await seed_cleans(world, 1)
    await world.handler().handle(command(apply=True))
    force_status(world.env, clean, PROPOSED)
    before = snapshot(world)

    result = await world.handler().handle(command(apply=True))

    (item,) = result.items
    assert (item.verdict, item.replayed, item.decision_seq) == ("accept", True, 1)
    assert snapshot(world) == before
    assert result.counts.accepted == 1


# --- fail closed (contract: lookup_unavailable) ----------------------------------------------------


@pytest.mark.parametrize(
    ("finder", "verdict", "reasons"),
    [
        pytest.param(ScriptedFinder(fail=True), "skip", ("lookup_unavailable",), id="finder-error"),
        pytest.param(
            ScriptedFinder(semantic_state="unavailable"),
            "skip",
            ("lookup_unavailable",),
            id="semantic-unavailable",
        ),
        pytest.param(
            ScriptedFinder(semantic_state="absent"), "accept", ("clean",), id="semantic-absent"
        ),
    ],
)
async def test_a_failed_or_degraded_lookup_fails_closed_but_an_absent_index_does_not(
    finder: ScriptedFinder, verdict: str, reasons: tuple[str, ...]
) -> None:
    """Kind: new"""
    world = await make_world()
    clean = await world.seed("c", CLEAN_1)

    result = await world.handler(reconciler=world.reconciler(finder=finder)).handle(
        command(apply=True)
    )

    assert triples(result) == [(clean.value, verdict, reasons)]
    expected = ACCEPTED if verdict == "accept" else PROPOSED
    assert world.env.store.knowledge[clean.value].status is expected


# --- conflict and skips that need the store --------------------------------------------------------


async def test_a_live_contradiction_skips_as_conflict() -> None:
    """Kind: new"""
    world = await make_world()
    left = await world.seed("l", CLEAN_1)
    right = await world.seed("r", CLEAN_2)
    await seed_assertion(world.env, AssertionPredicateEnum.CONTRADICTS, left, right, project="acme")

    result = await world.handler().handle(command())

    assert triples(result) == [
        (left.value, "skip", ("conflict",)),
        (right.value, "skip", ("conflict",)),
    ]


async def test_a_retracted_contradiction_does_not_block() -> None:
    """Kind: new"""
    world = await make_world()
    left = await world.seed("l", CLEAN_1)
    right = await world.seed("r", CLEAN_2)
    assertion = await seed_assertion(
        world.env, AssertionPredicateEnum.CONTRADICTS, left, right, project="acme"
    )
    force_status(world.env, assertion, RecordStatusEnum.RETRACTED)

    result = await world.handler().handle(command())

    assert [t[1] for t in triples(result)] == ["accept", "accept"]


# --- races and failures ----------------------------------------------------------------------------


async def test_a_record_revised_after_the_listing_is_skipped_as_revision_conflict() -> None:
    """Kind: new"""
    world = await make_world()
    first, second = await seed_cleans(world, 2)

    async def revise_first(page: Any) -> None:
        await world.env.base.revise_knowledge.handle(revise_command(first, "rv", expected=1))

    world.read.after_page = revise_first

    result = await world.handler().handle(command(apply=True))

    assert triples(result) == [
        (first.value, "skip", ("revision_conflict",)),
        (second.value, "accept", ("clean",)),
    ]
    assert world.env.store.knowledge[first.value].status is PROPOSED
    assert world.env.store.decisions.get(first.value, []) == []


async def test_a_record_decided_after_the_listing_is_skipped_as_revision_conflict() -> None:
    """Kind: new"""
    world = await make_world()
    (clean,) = await seed_cleans(world, 1)

    async def decide(page: Any) -> None:
        force_status(world.env, clean, ACCEPTED)

    world.read.after_page = decide

    result = await world.handler().handle(command(apply=True))

    assert triples(result) == [(clean.value, "skip", ("revision_conflict",))]
    assert result.counts.accepted == 0


async def test_a_conflicting_commit_becomes_a_skip_and_the_run_continues() -> None:
    """Kind: new"""
    world = await make_world()
    first, second, third = await seed_cleans(world, 3)
    factory = RecordingUowFactory(
        world.env.store, fail_on_commit=2, error=RevisionConflictError("raced", {})
    )

    result = await world.handler(factory).handle(command(apply=True))

    assert triples(result) == [
        (first.value, "accept", ("clean",)),
        (second.value, "skip", ("revision_conflict",)),
        (third.value, "accept", ("clean",)),
    ]
    assert result.counts.accepted == 2 and result.counts.skipped == 1
    assert world.env.store.knowledge[second.value].status is PROPOSED


async def test_a_run_stopping_failure_carries_the_resume_metadata() -> None:
    """Kind: new"""
    world = await make_world()
    first, second, third = await seed_cleans(world, 3)
    factory = RecordingUowFactory(world.env.store, fail_on_commit=3)

    with pytest.raises(GraphStoreUnavailableError) as raised:
        await world.handler(factory).handle(command(apply=True))

    assert raised.value.metadata["accepted_before_failure"] == 2
    assert raised.value.metadata["last_accepted_id"] == second.value
    assert any("Rerun" in step for step in raised.value.next_steps)
    assert [world.env.store.knowledge[r.value].status for r in (first, second, third)] == [
        ACCEPTED,
        ACCEPTED,
        PROPOSED,
    ]

    resumed = await world.handler().handle(command(apply=True))

    assert triples(resumed) == [(third.value, "accept", ("clean",))]
    assert all(len(world.env.store.decisions[r.value]) == 1 for r in (first, second, third))


# --- selection: limit, cursor, project -------------------------------------------------------------


async def test_the_limit_cuts_the_queue_and_the_cursor_continues_it() -> None:
    """Kind: new"""
    world = await make_world()
    ids = [r.value for r in await seed_cleans(world, 5)]

    page1 = await world.handler().handle(command(limit=2))
    page2 = await world.handler().handle(command(limit=2, cursor=page1.next_cursor))
    page3 = await world.handler().handle(command(limit=2, cursor=page2.next_cursor))

    assert [i.id for i in page1.items] == ids[:2] and page1.counts.evaluated == 2
    assert page1.next_cursor == ids[1]
    assert [i.id for i in page2.items] == ids[2:4] and page2.next_cursor == ids[3]
    assert [i.id for i in page3.items] == ids[4:] and page3.next_cursor is None


async def test_the_project_filter_keeps_that_project_and_space_wide_records() -> None:
    """Kind: new"""
    world = await make_world()
    acme = await world.seed("a", CLEAN_1, project="acme")
    other = await world.seed("o", CLEAN_2, project="zeta")
    space_wide = await world.seed("s", CLEAN_3, project=None)

    result = await world.handler().handle(command(project=Key(value="acme")))

    assert triples(result) == [
        (acme.value, "accept", ("clean",)),
        (space_wide.value, "skip", ("scope_requires_user",)),
    ]
    assert other.value not in by_id(result)
    assert world.read.calls == [("acme", 50, None)]


# --- errors ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("apply", [False, True])
async def test_the_review_schema_step_is_required_even_to_preview(apply: bool) -> None:
    """Kind: new"""
    world = await make_world(steps=("core",))

    with pytest.raises(StoreNotInitialisedError) as raised:
        await world.handler().handle(command(apply=apply))

    assert raised.value.metadata["missing_steps"] == ["review"]


async def test_an_unknown_space_is_refused() -> None:
    """Kind: new"""
    world = await make_world()

    with pytest.raises(SpaceNotFoundError):
        await world.handler().handle(command(space_key=Key(value="nowhere")))
