"""`review auto-approve` over the pinned Neo4j container (AC1..AC5).

The related-record lookup is a scripted finder that names the accepted base record; the scores come
from the text overlap with what the real read adapter returns, so duplicate and related are real.
Every test builds the handler inside its body, so a missing feature fails the test, not the fixture.
"""

from dataclasses import dataclass

import pytest
from tests.support.auto_approve_fakes import (
    BASE,
    CLEAN_1,
    CLEAN_2,
    CLEAN_3,
    CLEAN_4,
    CLEAN_5,
    INVOKER_TEXT,
    RELATED,
    ScriptedFinder,
    by_id,
    command,
    triples,
)
from tests.support.review_commands import (
    USER,
    accept_knowledge_command,
    retract_knowledge_command,
)
from tests.support.review_support import (
    MIGRATED,
    CommitFailingFactory,
    ReviewNeo4jEnv,
    count_nodes,
    decisions_of,
    graph_digest,
    stored_status,
)

from noesis.bounded_context.knowledge.application.handlers.queries.get_review_states_handler import (
    GetReviewStatesQuery,
)
from noesis.bounded_context.knowledge.domain.value_objects import (
    AssertionPredicateEnum,
    Key,
    RecordId,
)
from noesis.exceptions import GraphStoreUnavailableError

pytestmark = [pytest.mark.integration, pytest.mark.neo4j]

CLEAN_TEXTS = (CLEAN_1, CLEAN_2, CLEAN_3, CLEAN_4, CLEAN_5)


@dataclass(frozen=True, slots=True)
class Mixed:
    """The accepted base and five proposed records, ids ascending in field order."""

    base: RecordId
    clean: RecordId
    duplicate: RecordId
    related: RecordId
    space_wide: RecordId
    odd_subtype: RecordId

    @property
    def finder(self) -> ScriptedFinder:
        return ScriptedFinder([(self.base.value, "knowledge", "authoritative")])


async def mixed(env: ReviewNeo4jEnv) -> Mixed:
    return Mixed(
        base=await env.seed_accepted("base", project="acme", title=BASE[0], body=BASE[1]),
        clean=await env.capture("clean", project="acme", title=CLEAN_1[0], body=CLEAN_1[1]),
        duplicate=await env.capture("dup", project="acme", title=BASE[0], body=BASE[1]),
        related=await env.capture("rel", project="acme", title=RELATED[0], body=RELATED[1]),
        space_wide=await env.capture("space", title=CLEAN_2[0], body=CLEAN_2[1]),
        odd_subtype=await env.capture(
            "sub", project="acme", title=CLEAN_3[0], body=CLEAN_3[1], subtype="preference"
        ),
    )


# --- AC2, AC3 ------------------------------------------------------------------------------------


async def test_apply_promotes_the_clean_record_and_leaves_the_rest_proposed(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new (AC2)"""
    world = await mixed(review_env)

    result = await review_env.auto_approve(finder=world.finder).handle(command(apply=True))

    settings = review_env.settings
    assert stored_status(settings, world.clean.value) == "accepted"
    for rest in (world.duplicate, world.related, world.space_wide, world.odd_subtype):
        assert stored_status(settings, rest.value) == "proposed"
    counts = result.counts
    assert (counts.evaluated, counts.accepted, counts.skipped, counts.revise) == (5, 1, 3, 1)
    assert result.applied is True


async def test_a_duplicate_and_a_modifying_record_are_reported_not_accepted(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new (AC3)"""
    world = await mixed(review_env)
    records_before = count_nodes(review_env.settings, "Record")

    result = await review_env.auto_approve(finder=world.finder).handle(command(apply=True))

    items = by_id(result)
    duplicate, related = items[world.duplicate.value], items[world.related.value]
    assert (duplicate.verdict, tuple(duplicate.reasons)) == ("skip", ("duplicate",))
    assert (duplicate.existing_id, duplicate.score) == (world.base.value, 1.0)
    assert (related.verdict, tuple(related.reasons)) == ("revise", ("modifies_authoritative",))
    assert related.existing_id == world.base.value and 0.3 <= related.score < 0.8
    assert count_nodes(review_env.settings, "Record") == records_before  # nothing merged or created
    assert decisions_of(review_env.settings, world.duplicate.value) == []
    assert decisions_of(review_env.settings, world.related.value) == []
    assert triples(result)[3:] == [
        (world.space_wide.value, "skip", ("scope_requires_user",)),
        (world.odd_subtype.value, "skip", ("subtype_not_allowed",)),
    ]


async def test_the_facts_read_from_the_store_drive_the_migrated_and_conflict_skips(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new. Tags and live contradictions are read by the real adapter, not faked."""
    migrated = await review_env.capture(
        "m", project="acme", tags=(MIGRATED,), title=CLEAN_4[0], body=CLEAN_4[1]
    )
    left = await review_env.capture("l", project="acme", title=CLEAN_1[0], body=CLEAN_1[1])
    right = await review_env.capture("r", project="acme", title=CLEAN_2[0], body=CLEAN_2[1])
    await review_env.propose(
        AssertionPredicateEnum.CONTRADICTS, left, right, "contradiction", project="acme"
    )

    result = await review_env.auto_approve().handle(command())

    assert triples(result) == [
        (migrated.value, "skip", ("migrated_origin",)),
        (left.value, "skip", ("conflict",)),
        (right.value, "skip", ("conflict",)),
    ]


# --- AC4 -----------------------------------------------------------------------------------------


async def test_the_accept_writes_one_review_log_entry_with_the_agent_actor_and_a_reason(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new (AC4)"""
    world = await mixed(review_env)

    await review_env.auto_approve(finder=world.finder).handle(command(apply=True))

    (decision,) = decisions_of(review_env.settings, world.clean.value)
    assert (decision["seq"], decision["transition"]) == (1, "accept")
    assert (decision["from_status"], decision["to_status"]) == ("proposed", "accepted")
    assert decision["actor_kind"] == "agent" and decision.get("actor_session") is None
    assert (decision["basis"], decision["reason"]) == ("auto_approval", INVOKER_TEXT)
    assert decision["pinned_revision"] == 1


async def test_an_auto_accepted_record_can_be_retracted_and_the_first_decision_stays(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new (AC4)"""
    world = await mixed(review_env)
    await review_env.auto_approve(finder=world.finder).handle(command(apply=True))
    (first,) = decisions_of(review_env.settings, world.clean.value)

    await review_env.retract_knowledge().handle(
        retract_knowledge_command(world.clean, "ret-1", reason="wrong")
    )

    assert stored_status(review_env.settings, world.clean.value) == "retracted"
    decisions = decisions_of(review_env.settings, world.clean.value)
    assert [d["seq"] for d in decisions] == [1, 2]
    assert decisions[0] == first and decisions[0]["basis"] == "auto_approval"
    assert decisions[1]["transition"] == "retract"


async def test_the_new_basis_needs_no_schema_change_and_review_reads_still_work(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new (spec O-5)"""
    clean = await review_env.capture("c", project="acme", title=CLEAN_1[0], body=CLEAN_1[1])

    await review_env.auto_approve().handle(command(apply=True))

    assert [d["basis"] for d in decisions_of(review_env.settings, clean.value)] == ["auto_approval"]
    (state,) = await review_env.get_review_states.handle(
        GetReviewStatesQuery(space_key=Key(value="default"), record_ids=(clean,))
    )
    assert state.head_revision == 1


# --- AC1 -----------------------------------------------------------------------------------------


async def test_preview_leaves_the_whole_graph_byte_identical(review_env: ReviewNeo4jEnv) -> None:
    """Kind: new (AC1)"""
    world = await mixed(review_env)
    digest = graph_digest(review_env.settings)

    result = await review_env.auto_approve(finder=world.finder).handle(command())

    assert graph_digest(review_env.settings) == digest
    assert result.applied is False and result.counts.evaluated == 5
    assert {str(i.verdict) for i in result.items} == {"accept", "skip", "revise"}


# --- AC5 -----------------------------------------------------------------------------------------


async def test_a_second_apply_accepts_nothing_and_writes_nothing(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new (AC5)"""
    world = await mixed(review_env)
    handler = review_env.auto_approve(finder=world.finder)
    first = await handler.handle(command(apply=True))
    digest = graph_digest(review_env.settings)
    decisions = count_nodes(review_env.settings, "Decision")

    second = await review_env.auto_approve(finder=world.finder).handle(command(apply=True))

    assert second.counts.accepted == 0
    assert world.clean.value not in by_id(second)
    assert [t for t in triples(first) if t[0] != world.clean.value] == triples(second)
    assert graph_digest(review_env.settings) == digest
    assert count_nodes(review_env.settings, "Decision") == decisions
    assert [d["seq"] for d in decisions_of(review_env.settings, world.clean.value)] == [1]


async def test_a_retracted_auto_accept_is_not_accepted_again(review_env: ReviewNeo4jEnv) -> None:
    """Kind: new (AC5)"""
    world = await mixed(review_env)
    await review_env.auto_approve(finder=world.finder).handle(command(apply=True))
    await review_env.retract_knowledge().handle(
        retract_knowledge_command(world.clean, "ret-1", reason="wrong")
    )
    digest = graph_digest(review_env.settings)

    result = await review_env.auto_approve(finder=world.finder).handle(command(apply=True))

    assert world.clean.value not in by_id(result)
    assert stored_status(review_env.settings, world.clean.value) == "retracted"
    assert graph_digest(review_env.settings) == digest


async def test_a_crash_midway_then_a_rerun_decides_each_record_once(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new"""
    records = [
        await review_env.capture(f"c{n}", project="acme", title=t[0], body=t[1])
        for n, t in enumerate(CLEAN_TEXTS[:3])
    ]
    factory = CommitFailingFactory(review_env.uow, fail_on=2)

    with pytest.raises(GraphStoreUnavailableError) as raised:
        await review_env.auto_approve(factory).handle(command(apply=True))

    assert raised.value.metadata["accepted_before_failure"] == 1
    assert raised.value.metadata["last_accepted_id"] == records[0].value
    assert any("Rerun" in step for step in raised.value.next_steps)

    await review_env.auto_approve().handle(command(apply=True))

    assert [stored_status(review_env.settings, r.value) for r in records] == ["accepted"] * 3
    for record in records:
        assert [d["seq"] for d in decisions_of(review_env.settings, record.value)] == [1]
    assert count_nodes(review_env.settings, "Decision") == 3


# --- selection with the real adapter ---------------------------------------------------------------


async def test_limit_and_cursor_page_through_the_proposed_records_in_id_order(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new"""
    ids = [
        (await review_env.capture(f"c{n}", project="acme", title=t[0], body=t[1])).value
        for n, t in enumerate(CLEAN_TEXTS)
    ]

    page1 = await review_env.auto_approve().handle(command(limit=2))
    page2 = await review_env.auto_approve().handle(command(limit=2, cursor=page1.next_cursor))
    page3 = await review_env.auto_approve().handle(command(limit=2, cursor=page2.next_cursor))

    assert [i.id for i in page1.items] == ids[:2] and page1.next_cursor == ids[1]
    assert [i.id for i in page2.items] == ids[2:4] and page2.next_cursor == ids[3]
    assert [i.id for i in page3.items] == ids[4:] and page3.next_cursor is None


async def test_the_project_filter_reads_that_project_and_space_wide_records_only(
    review_env: ReviewNeo4jEnv,
) -> None:
    """Kind: new"""
    acme = await review_env.capture("a", project="acme", title=CLEAN_1[0], body=CLEAN_1[1])
    other = await review_env.capture("o", project="zeta", title=CLEAN_2[0], body=CLEAN_2[1])
    wide = await review_env.capture("w", title=CLEAN_3[0], body=CLEAN_3[1])

    result = await review_env.auto_approve().handle(command(project=Key(value="acme")))

    assert other.value not in by_id(result)
    assert triples(result) == [
        (acme.value, "accept", ("clean",)),
        (wide.value, "skip", ("scope_requires_user",)),
    ]


# --- guards ----------------------------------------------------------------------------------------


async def test_manual_accept_and_retract_still_work(review_env: ReviewNeo4jEnv) -> None:
    """Kind: guard. Passes today: the review lifecycle is unchanged except for the new enum value."""
    record = await review_env.capture("k", project="acme", title=CLEAN_1[0], body=CLEAN_1[1])

    await review_env.accept_knowledge().handle(accept_knowledge_command(record, "a1", actor=USER))
    assert stored_status(review_env.settings, record.value) == "accepted"
    await review_env.retract_knowledge().handle(retract_knowledge_command(record, "r1"))

    assert stored_status(review_env.settings, record.value) == "retracted"
    decisions = decisions_of(review_env.settings, record.value)
    assert [(d["seq"], d["transition"], d["basis"]) for d in decisions] == [
        (1, "accept", "user"),
        (2, "retract", "user"),
    ]
