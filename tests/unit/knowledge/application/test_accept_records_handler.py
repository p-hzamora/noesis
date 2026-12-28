"""AcceptRecordsHandler: several records in one call, derived keys, partial failure."""

import pytest
from tests.support.knowledge_commands import racing_factory
from tests.support.knowledge_support import AGENT, DEFAULT_SPACE_KEY, FakeKnowledgeUnitOfWork
from tests.support.review_commands import (
    USER,
    accept_assertion_command,
    accept_knowledge_command,
    propose_command,
    retract_knowledge_command,
)
from tests.support.review_fakes import ReviewEnv, make_review_env, seed_assertion, seed_knowledge

from noesis.bounded_context.knowledge.application.dtos import AcceptManyResultDto
from noesis.bounded_context.knowledge.application.handlers.commands.accept_records_handler import (
    AcceptRecordsCommand,
    AcceptTarget,
)
from noesis.bounded_context.knowledge.domain.value_objects import (
    Actor,
    AssertionPredicateEnum,
    RecordId,
    RecordStatusEnum,
)
from noesis.exceptions import (
    GraphStoreUnavailableError,
    InvalidRecordError,
    InvalidStatusTransitionError,
    ReviewAcceptIncompleteError,
    RevisionConflictError,
    StoreNotInitialisedError,
)

pytestmark = pytest.mark.unit

MISSING = RecordId(value="01ARZ3NDEKTSV4RRFFQ69G5FAV")


def command(
    *targets: tuple[RecordId, int | None],
    actor: Actor = AGENT,
    reason: str | None = None,
    apply: bool = True,
    key: str | None = None,
) -> AcceptRecordsCommand:
    return AcceptRecordsCommand(
        space_key=DEFAULT_SPACE_KEY,
        actor=actor,
        targets=tuple(AcceptTarget(record_id=r, expected_revision=v) for r, v in targets),
        reason=reason,
        apply=apply,
        idempotency_key=key,
    )


def status_of(env: ReviewEnv, record_id: RecordId) -> RecordStatusEnum:
    record = env.store.knowledge.get(record_id.value) or env.store.assertions[record_id.value]
    return record.status


def review_ledger_keys(env: ReviewEnv) -> list[str]:
    return [key for (_, key), e in env.store.ledger.items() if e.command.startswith("review.")]


async def test_several_knowledge_records_are_accepted_in_the_order_given() -> None:
    env = await make_review_env()
    first = await seed_knowledge(env, "c1", project="acme")
    second = await seed_knowledge(env, "c2", project="acme")
    third = await seed_knowledge(env, "c3", project="acme")

    result = await env.accept_records().handle(
        command((third, 1), (first, 1), (second, 1), reason="reviewed")
    )

    assert isinstance(result, AcceptManyResultDto)
    assert [i.id for i in result.items] == [third.value, first.value, second.value]
    assert {i.outcome for i in result.items} == {"accepted"}
    assert (result.applied, result.counts.requested) == (True, 3)
    assert (result.counts.accepted, result.counts.failed) == (3, 0)
    assert all(status_of(env, r) is RecordStatusEnum.ACCEPTED for r in (first, second, third))
    reasons = {d.reason for r in (first, second, third) for d in env.store.decisions[r.value]}
    assert reasons == {"reviewed"}
    decided = [d.seq for r in (third, first, second) for d in env.store.decisions[r.value]]
    assert decided == [1, 1, 1]


async def test_knowledge_and_an_assertion_are_dispatched_to_their_handlers() -> None:
    env = await make_review_env()
    subject = await seed_knowledge(env, "c1")
    object_ = await seed_knowledge(env, "c2")
    assertion = await seed_assertion(env, AssertionPredicateEnum.SUPPORTS, subject, object_)

    result = await env.accept_records().handle(
        command((subject, 1), (assertion, 7), (object_, 1), actor=USER)
    )

    assert [(i.type, i.outcome) for i in result.items] == [
        ("knowledge", "accepted"),
        ("assertion", "accepted"),
        ("knowledge", "accepted"),
    ]
    assert result.items[1].pinned_revision is None
    assert status_of(env, assertion) is RecordStatusEnum.ACCEPTED


async def test_a_failing_record_does_not_stop_the_others_and_every_outcome_is_reported() -> None:
    env = await make_review_env()
    good = await seed_knowledge(env, "c1", project="acme")
    stale = await seed_knowledge(env, "c2", project="acme")
    later = await seed_knowledge(env, "c3", project="acme")

    with pytest.raises(ReviewAcceptIncompleteError) as raised:
        await env.accept_records().handle(command((good, 1), (stale, 9), (MISSING, 1), (later, 1)))

    metadata = raised.value.metadata
    assert metadata["applied"] is True
    assert metadata["counts"] == {"requested": 4, "accepted": 2, "failed": 2}
    items = metadata["items"]
    assert isinstance(items, list)
    assert [(i["id"], i["outcome"]) for i in items] == [  # type: ignore[index]
        (good.value, "accepted"),
        (stale.value, "failed"),
        (MISSING.value, "failed"),
        (later.value, "accepted"),
    ]
    assert items[1]["code"] == "KNOWLEDGE_202_REVISION_CONFLICT"  # type: ignore[index]
    assert items[2]["code"] == "KNOWLEDGE_201_RECORD_NOT_FOUND"  # type: ignore[index]
    assert items[1]["message"] and "next_steps" in items[1]  # type: ignore[index,operator]
    assert items[0]["decision_seq"] == 1 and "code" not in items[0]  # type: ignore[index,operator]
    assert status_of(env, good) is RecordStatusEnum.ACCEPTED
    assert status_of(env, later) is RecordStatusEnum.ACCEPTED
    assert status_of(env, stale) is RecordStatusEnum.PROPOSED


async def test_one_failing_record_surfaces_its_own_error_unchanged() -> None:
    env = await make_review_env()
    record_id = await seed_knowledge(env, "c1", project="acme")

    with pytest.raises(RevisionConflictError):
        await env.accept_records().handle(command((record_id, 5)))


async def test_a_preview_writes_nothing_and_counts_would_accept() -> None:
    env = await make_review_env()
    first = await seed_knowledge(env, "c1", project="acme")
    second = await seed_knowledge(env, "c2", project="acme")

    result = await env.accept_records().handle(command((first, 1), (second, 1), apply=False))

    assert result.applied is False
    assert [i.outcome for i in result.items] == ["would_accept", "would_accept"]
    assert result.counts.accepted == 2
    assert status_of(env, first) is RecordStatusEnum.PROPOSED
    assert review_ledger_keys(env) == []
    assert env.store.decisions.get(first.value, []) == []


async def test_a_preview_with_a_failure_reports_every_record_and_writes_nothing() -> None:
    env = await make_review_env()
    good = await seed_knowledge(env, "c1", project="acme")

    with pytest.raises(ReviewAcceptIncompleteError) as raised:
        await env.accept_records().handle(command((good, 1), (MISSING, 1), apply=False))

    assert raised.value.metadata["applied"] is False
    assert raised.value.metadata["counts"] == {"requested": 2, "accepted": 1, "failed": 1}
    assert status_of(env, good) is RecordStatusEnum.PROPOSED


async def test_the_same_request_derives_the_same_key_and_a_retry_replays() -> None:
    env = await make_review_env()
    first = await seed_knowledge(env, "c1", project="acme")
    second = await seed_knowledge(env, "c2", project="acme")
    handler = env.accept_records()

    one = await handler.handle(command((first, 1), (second, 1)))
    keys = review_ledger_keys(env)
    again = await handler.handle(command((first, 1), (second, 1)))

    assert [i.replayed for i in one.items] == [False, False]
    assert [i.replayed for i in again.items] == [True, True]
    assert review_ledger_keys(env) == keys
    assert all(k.startswith("review.accept:") and not k.endswith(":") for k in keys)
    assert len(env.store.decisions[first.value]) == 1


async def test_a_different_reason_derives_a_different_key() -> None:
    env = await make_review_env()
    record_id = await seed_knowledge(env, "c1", project="acme")
    handler = env.accept_records()
    await handler.handle(command((record_id, 1), reason="one"))

    # A new key means no replay and no reused-key error: the record is simply decided already.
    with pytest.raises(InvalidStatusTransitionError):
        await handler.handle(command((record_id, 1), reason="two"))
    assert len(review_ledger_keys(env)) == 1


async def test_an_explicit_key_still_works_for_one_record() -> None:
    env = await make_review_env()
    record_id = await seed_knowledge(env, "c1", project="acme")

    result = await env.accept_records().handle(command((record_id, 1), key="mine"))

    assert result.items[0].outcome == "accepted"
    assert review_ledger_keys(env) == ["mine"]


async def test_an_explicit_key_with_several_records_or_a_repeated_id_is_refused() -> None:
    env = await make_review_env()
    first = await seed_knowledge(env, "c1", project="acme")
    second = await seed_knowledge(env, "c2", project="acme")

    with pytest.raises(InvalidRecordError):
        await env.accept_records().handle(command((first, 1), (second, 1), key="k"))
    with pytest.raises(InvalidRecordError):
        await env.accept_records().handle(command((first, 1), (first, 1)))

    assert review_ledger_keys(env) == []


async def test_a_derived_key_race_replays_the_winner() -> None:
    env = await make_review_env()
    record_id = await seed_knowledge(env, "c1", project="acme")

    async def competitor() -> None:
        await env.accept_records().handle(command((record_id, 1)))

    result = await env.accept_records(racing_factory(env.store, competitor)).handle(
        command((record_id, 1))
    )

    assert result.items[0].replayed is True
    assert len(env.store.decisions[record_id.value]) == 1


async def test_an_empty_key_never_reaches_the_ledger_and_a_missing_one_is_derived() -> None:
    env = await make_review_env()
    record_id = await seed_knowledge(env, "c1", project="acme")

    with pytest.raises(InvalidRecordError):
        await env.accept_knowledge().handle(accept_knowledge_command(record_id, key=""))
    assert review_ledger_keys(env) == []

    await env.accept_knowledge().handle(accept_knowledge_command(record_id, key=None))
    assert [k.startswith("review.accept:") for k in review_ledger_keys(env)] == [True]


async def test_accept_assertion_without_a_key_derives_one_and_retract_does_too() -> None:
    env = await make_review_env()
    subject = await seed_knowledge(env, "c1")
    object_ = await seed_knowledge(env, "c2")
    assertion = await seed_assertion(env, AssertionPredicateEnum.SUPPORTS, subject, object_)
    await env.accept_assertion().handle(accept_assertion_command(assertion, None, actor=USER))
    await env.retract_knowledge().handle(retract_knowledge_command(subject, None))

    keys = review_ledger_keys(env)
    assert sorted(k.split(":")[0] for k in keys) == ["review.accept", "review.retract"]
    again = await env.retract_knowledge().handle(retract_knowledge_command(subject, None))
    assert again.replayed is True


async def test_propose_still_requires_a_key() -> None:
    env = await make_review_env()
    subject = await seed_knowledge(env, "c1")
    object_ = await seed_knowledge(env, "c2")

    with pytest.raises(InvalidRecordError):
        await env.propose_assertion().handle(
            propose_command(AssertionPredicateEnum.SUPPORTS, subject, object_, key=None)
        )


class _FailingSecondCommit(FakeKnowledgeUnitOfWork):
    commits: list[int] = []  # noqa: RUF012 - shared on purpose across units of work

    async def commit(self) -> None:
        self.commits.append(1)
        if len(self.commits) == 2:
            raise GraphStoreUnavailableError("down", {"phase": "commit"})
        await super().commit()


async def test_an_infrastructure_failure_stops_the_run_and_reports_what_was_accepted() -> None:
    env = await make_review_env()
    first = await seed_knowledge(env, "c1", project="acme")
    second = await seed_knowledge(env, "c2", project="acme")
    third = await seed_knowledge(env, "c3", project="acme")
    _FailingSecondCommit.commits = []

    with pytest.raises(GraphStoreUnavailableError) as raised:
        await env.accept_records(lambda: _FailingSecondCommit(env.store)).handle(
            command((first, 1), (second, 1), (third, 1))
        )

    metadata = raised.value.metadata
    assert metadata["accepted_before_failure"] == 1
    assert metadata["accepted_ids"] == [first.value]
    assert metadata["stopped_at"] == second.value
    assert status_of(env, first) is RecordStatusEnum.ACCEPTED
    assert status_of(env, third) is RecordStatusEnum.PROPOSED
    assert raised.value.next_steps


async def test_a_missing_schema_step_stops_before_any_write() -> None:
    env = await make_review_env(steps=("core",))
    record_id = await seed_knowledge(env, "c1", project="acme")

    with pytest.raises(StoreNotInitialisedError) as raised:
        await env.accept_records().handle(command((record_id, 1), (MISSING, 1)))

    assert "accepted_before_failure" not in raised.value.metadata
    assert review_ledger_keys(env) == []
