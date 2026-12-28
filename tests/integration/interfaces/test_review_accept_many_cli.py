"""`review accept` with several IDs and `review queue` output, in-process over the fake store.

The command line, the JSON and text output and the exit codes run through the real Typer app;
only the handlers are swapped for the unit-test fakes (no Neo4j needed). The Neo4j variants live
in `test_review_cli_neo4j.py`.
"""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from tests.support.knowledge_cli_support import run_json, use_closed_store
from tests.support.review_fakes import ReviewEnv, make_review_env, seed_assertion, seed_knowledge
from tests.support.review_support import HARNESS_MARKERS, attach_terminal

from noesis.bounded_context.knowledge.domain.value_objects import AssertionPredicateEnum, RecordId
from noesis.interfaces.cli import run

pytestmark = pytest.mark.integration

MISSING = "01ARZ3NDEKTSV4RRFFQ69G5FAV"


@pytest.fixture
def review(monkeypatch: pytest.MonkeyPatch) -> ReviewEnv:
    """A fake store, the CLI acting as the user in a terminal, handlers over the fakes."""
    use_closed_store(monkeypatch)
    monkeypatch.setenv("NOESIS_KNOWLEDGE_SPACE", "default")
    for marker in HARNESS_MARKERS:
        monkeypatch.delenv(marker, raising=False)
    attach_terminal(monkeypatch)
    env: ReviewEnv = asyncio.run(make_review_env())
    handlers = SimpleNamespace(
        accept_records=env.accept_records(),
        list_review_queue=env.list_review_queue,
        get_review_states=env.get_review_states,
        retract_knowledge=env.retract_knowledge(),
        retract_assertion=env.retract_assertion(),
    )

    async def with_fakes(_environment: object, use: Any) -> Any:
        return await use(handlers)

    monkeypatch.setattr("noesis.interfaces.cli.commands.review_commands.with_knowledge", with_fakes)
    return env


def _seed(review: ReviewEnv, count: int) -> list[RecordId]:
    async def go() -> list[RecordId]:
        return [await seed_knowledge(review, f"c{i}", project="acme") for i in range(count)]

    return asyncio.run(go())


def _ok(envelope: dict[str, object]) -> dict[str, Any]:
    assert envelope["ok"] is True, envelope
    result = envelope["result"]
    assert isinstance(result, dict)
    return result


def _err(envelope: dict[str, object]) -> dict[str, Any]:
    assert envelope["ok"] is False, envelope
    error = envelope["error"]
    assert isinstance(error, dict)
    return error


ITEM_FIELDS = {
    "id",
    "outcome",
    "type",
    "status",
    "pinned_revision",
    "decision_seq",
    "basis",
    "effects",
    "conflicts",
    "applied",
    "replayed",
}


def test_one_id_with_its_revision_returns_a_list_without_a_key(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    (record,) = _seed(review, 1)

    code, envelope = run_json(capsys, ["review", "accept", f"{record.value}@1", "--yes"])

    result = _ok(envelope)
    assert code == 0
    assert (result["applied"], result["counts"]) == (
        True,
        {"requested": 1, "accepted": 1, "failed": 0},
    )
    assert [set(i) for i in result["items"]] == [ITEM_FIELDS]
    assert result["items"][0]["id"] == record.value
    assert result["items"][0]["outcome"] == "accepted"


def test_the_old_form_still_works(review: ReviewEnv, capsys: pytest.CaptureFixture[str]) -> None:
    (record,) = _seed(review, 1)
    argv = ["review", "accept", record.value, "--expected-revision", "1", "--yes"]

    code, envelope = run_json(capsys, [*argv, "--idempotency-key", "k1"])

    assert code == 0
    assert _ok(envelope)["items"][0]["pinned_revision"] == 1
    assert "k1" in {k[1] for k in review.store.ledger}


def test_several_ids_are_accepted_in_order_and_a_retry_replays(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second, third = _seed(review, 3)
    argv = ["review", "accept", f"{third.value}@1", f"{first.value}@1", f"{second.value}@1"]

    code, envelope = run_json(capsys, [*argv, "--reason", "ok", "--yes"])
    retry_code, retry = run_json(capsys, [*argv, "--reason", "ok", "--yes"])

    assert code == retry_code == 0
    result = _ok(envelope)
    assert [i["id"] for i in result["items"]] == [third.value, first.value, second.value]
    assert result["counts"]["accepted"] == 3
    assert [i["replayed"] for i in _ok(retry)["items"]] == [True, True, True]


def test_a_preview_lists_would_accept_and_prints_the_hint_once(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second = _seed(review, 2)

    code = run(["review", "accept", f"{first.value}@1", f"{second.value}@1"])

    out = capsys.readouterr().out
    assert code == 0
    assert out.count("would accept knowledge") == 2
    assert out.count("preview only: pass --yes to apply") == 1


def test_a_partial_failure_exits_1_with_every_outcome_in_json(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second = _seed(review, 2)

    code, envelope = run_json(
        capsys,
        ["review", "accept", f"{first.value}@1", f"{second.value}@7", f"{MISSING}@1", "--yes"],
    )

    error = _err(envelope)
    assert code == 1
    assert error["code"] == "KNOWLEDGE_297_REVIEW_ACCEPT_INCOMPLETE"
    assert error["metadata"]["counts"] == {"requested": 3, "accepted": 1, "failed": 2}
    items = error["metadata"]["items"]
    assert [(i["id"], i["outcome"]) for i in items] == [
        (first.value, "accepted"),
        (second.value, "failed"),
        (MISSING, "failed"),
    ]
    assert items[1]["code"] == "KNOWLEDGE_202_REVISION_CONFLICT"
    assert error["next_steps"]


def test_a_partial_failure_shows_each_record_and_why_in_text(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second = _seed(review, 2)

    code = run(["review", "accept", f"{first.value}@1", f"{second.value}@7", "--yes"])

    err = capsys.readouterr().err
    assert code == 1
    assert "KNOWLEDGE_297_REVIEW_ACCEPT_INCOMPLETE" in err
    assert f"id={first.value} outcome=accepted" in err
    assert f"id={second.value} outcome=failed code=KNOWLEDGE_202_REVISION_CONFLICT" in err


def test_one_failing_id_keeps_its_own_error_code(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    (record,) = _seed(review, 1)

    code, envelope = run_json(capsys, ["review", "accept", f"{record.value}@9", "--yes"])

    assert code == 1
    assert _err(envelope)["code"] == "KNOWLEDGE_202_REVISION_CONFLICT"


def test_knowledge_without_a_revision_is_still_refused(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    (record,) = _seed(review, 1)

    code, envelope = run_json(capsys, ["review", "accept", record.value, "--yes"])

    assert code == 1
    assert _err(envelope)["code"] == "KNOWLEDGE_223_EXPECTED_REVISION_REQUIRED"


def test_an_assertion_takes_a_bare_id_next_to_knowledge(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    subject, object_ = _seed(review, 2)
    assertion = asyncio.run(
        seed_assertion(review, AssertionPredicateEnum.SUPPORTS, subject, object_)
    )

    code, envelope = run_json(
        capsys, ["review", "accept", assertion.value, f"{subject.value}@1", "--yes"]
    )

    assert code == 0
    assert [i["type"] for i in _ok(envelope)["items"]] == ["assertion", "knowledge"]


def test_retract_without_a_key_derives_one(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    (record,) = _seed(review, 1)
    argv = ["review", "retract", record.value, "--reason", "wrong", "--yes"]

    code, envelope = run_json(capsys, argv)
    _, again = run_json(capsys, argv)

    assert code == 0
    assert _ok(envelope)["outcome"] == "rejected"
    assert _ok(again)["replayed"] is True


def test_the_queue_prints_a_pasteable_ref_for_knowledge_and_a_bare_id_for_assertions(
    review: ReviewEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    subject, object_ = _seed(review, 2)
    assertion = asyncio.run(
        seed_assertion(review, AssertionPredicateEnum.SUPPORTS, subject, object_)
    )

    code = run(["review", "queue"])
    text = capsys.readouterr().out
    json_code, envelope = run_json(capsys, ["review", "queue"])

    assert code == json_code == 0
    lines = text.splitlines()
    assert lines[0].startswith(f"{subject.value}@1 knowledge:")
    assert any(line.startswith(f"{assertion.value} assertion:") for line in lines)
    by_id = {i["id"]: i for i in _ok(envelope)["items"]}
    assert by_id[subject.value]["head_revision"] == 1
    assert by_id[assertion.value]["head_revision"] is None
