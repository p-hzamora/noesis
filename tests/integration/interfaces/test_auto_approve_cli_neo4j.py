"""`noesis review auto-approve` against the pinned Neo4j, in-process (AC1, AC2, AC4, AC5, C2).

Every record is seeded with its own vocabulary and no record is accepted beforehand, so the real
related-record lookup can only return proposed records, which the command ignores: the verdicts
do not depend on how the search ranks. Duplicate and related verdicts are covered in
`tests/integration/knowledge/test_auto_approve_neo4j.py`.
"""

from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from tests.support.auto_approve_fakes import CLEAN_1, CLEAN_2, CLEAN_3
from tests.support.knowledge_cli_support import run_json, use_store
from tests.support.review_support import (
    AGENT_SESSION,
    ReviewNeo4jEnv,
    attach_terminal,
    graph_digest,
    run_with_handlers,
)

from noesis.bounded_context.knowledge.domain.value_objects import RecordId
from noesis.shared_kernel.infrastructure.outbound.neo4j import Neo4jConnectionSettings

pytestmark = [pytest.mark.integration, pytest.mark.neo4j]

AUTO = ["review", "auto-approve"]
ITEM_KEYS = {"id", "title", "verdict", "reasons"}


@pytest.fixture
def store(
    neo4j_settings: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Neo4jConnectionSettings:
    """An initialised database in space `default`, the CLI configured for it."""
    use_store(monkeypatch, neo4j_settings)
    monkeypatch.setenv("NOESIS_KNOWLEDGE_SPACE", "default")
    assert run_json(capsys, ["store", "init"])[0] == 0
    return neo4j_settings


def _seed[T](settings: Neo4jConnectionSettings, use: Callable[[ReviewNeo4jEnv], Awaitable[T]]) -> T:
    return run_with_handlers(settings, use)


async def _three(env: ReviewNeo4jEnv) -> tuple[RecordId, RecordId, RecordId]:
    """Two clean acme records and one space-wide record."""
    return (
        await env.capture("c1", project="acme", title=CLEAN_1[0], body=CLEAN_1[1]),
        await env.capture("c2", project="acme", title=CLEAN_2[0], body=CLEAN_2[1]),
        await env.capture("w1", title=CLEAN_3[0], body=CLEAN_3[1]),
    )


def _agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NOESIS_SESSION_ID", AGENT_SESSION)


def _user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NOESIS_SESSION_ID", raising=False)
    attach_terminal(monkeypatch, tty=True)


def _result(envelope: dict[str, object]) -> dict[str, Any]:
    assert envelope.get("ok") is True, envelope
    result = envelope["result"]
    assert isinstance(result, dict)
    return result


def _error(envelope: dict[str, object]) -> dict[str, Any]:
    assert envelope.get("ok") is False, envelope
    error = envelope["error"]
    assert isinstance(error, dict)
    return error


def test_preview_envelope_lists_every_proposed_record_and_writes_nothing(
    store: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new (AC1)"""
    c1, c2, wide = _seed(store, _three)
    _agent(monkeypatch)
    digest = graph_digest(store)

    code, envelope = run_json(capsys, AUTO)

    result = _result(envelope)
    assert code == 0  # skips do not make the command fail
    assert result["applied"] is False
    assert result["counts"] == {"evaluated": 3, "accepted": 2, "skipped": 1, "revise": 0}
    assert [item["id"] for item in result["items"]] == [c1.value, c2.value, wide.value]
    for item in result["items"]:
        assert set(item) >= ITEM_KEYS
        assert item["verdict"] in {"accept", "skip", "revise"} and item["reasons"]
        assert item.get("decision_seq") is None
    assert result["items"][2]["reasons"] == ["scope_requires_user"]
    assert graph_digest(store) == digest


def test_dry_run_is_the_same_preview(
    store: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new"""
    _seed(store, _three)
    _agent(monkeypatch)
    digest = graph_digest(store)
    _, default = run_json(capsys, AUTO)

    code, dry = run_json(capsys, [*AUTO, "--dry-run"])

    assert code == 0 and _result(dry) == _result(default)
    assert graph_digest(store) == digest


def test_yes_applies_and_reports_the_decision_of_each_accept(
    store: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new (AC2)"""
    c1, c2, wide = _seed(store, _three)
    _agent(monkeypatch)

    code, envelope = run_json(capsys, [*AUTO, "--yes"])

    result = _result(envelope)
    assert code == 0 and result["applied"] is True
    assert result["counts"]["accepted"] == 2
    by_id = {item["id"]: item for item in result["items"]}
    assert by_id[c1.value]["decision_seq"] == 1 and by_id[c2.value]["decision_seq"] == 1
    statuses = {
        record.value: _result(run_json(capsys, ["record", "get", record.value])[1])["status"]
        for record in (c1, c2, wide)
    }
    assert statuses == {c1.value: "accepted", c2.value: "accepted", wide.value: "proposed"}


def test_the_review_log_shows_the_agent_actor_and_a_user_can_retract_the_acceptance(
    store: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new (AC4)"""
    c1, _, _ = _seed(store, _three)
    _agent(monkeypatch)
    assert run_json(capsys, [*AUTO, "--yes"])[0] == 0

    _, log = run_json(capsys, ["review", "log", c1.value])
    (entry,) = _result(log)["decisions"]
    _user(monkeypatch)
    code, retracted = run_json(
        capsys,
        ["review", "retract", c1.value, "--reason", "wrong", "--yes", "--idempotency-key", "r1"],
    )

    assert entry["actor"]["kind"] == "agent" and entry["basis"] == "auto_approval"
    assert entry["transition"] == "accept" and entry["reason"].startswith("auto-approve: clean")
    assert code == 0, retracted
    _, fetched = run_json(capsys, ["record", "get", c1.value])
    assert _result(fetched)["status"] == "retracted"


def test_a_second_yes_run_accepts_nothing_and_adds_no_log_entry(
    store: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new (AC5)"""
    c1, _, wide = _seed(store, _three)
    _agent(monkeypatch)
    assert run_json(capsys, [*AUTO, "--yes"])[0] == 0
    digest = graph_digest(store)

    code, envelope = run_json(capsys, [*AUTO, "--yes"])

    result = _result(envelope)
    assert code == 0 and result["applied"] is True
    assert result["counts"]["accepted"] == 0
    assert [item["id"] for item in result["items"]] == [wide.value]
    assert graph_digest(store) == digest
    assert len(_result(run_json(capsys, ["review", "log", c1.value])[1])["decisions"]) == 1


def test_project_filter_limit_and_cursor(
    store: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new"""
    c1, c2, _ = _seed(store, _three)
    _seed(
        store, lambda e: e.capture("z", project="zeta", title="Zeta only", body="Unrelated words.")
    )
    _agent(monkeypatch)

    code, first = run_json(capsys, [*AUTO, "--project", "acme", "--limit", "1"])
    cursor = _result(first)["next_cursor"]
    _, second = run_json(capsys, [*AUTO, "--project", "acme", "--limit", "1", "--cursor", cursor])

    assert code == 0
    assert _result(first)["counts"]["evaluated"] == 1
    assert [i["id"] for i in _result(first)["items"]] == [c1.value] and cursor == c1.value
    assert [i["id"] for i in _result(second)["items"]] == [c2.value]


def test_the_success_envelope_has_the_same_top_level_keys_as_review_accept(
    store: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new (C2)"""
    c1, _, _ = _seed(store, _three)
    _agent(monkeypatch)
    _, accept = run_json(capsys, ["review", "accept", c1.value, "--expected-revision", "1"])

    code, envelope = run_json(capsys, AUTO)

    assert code == 0 and set(envelope) == set(accept)


def test_a_store_that_was_never_initialised_is_a_knowledge_204_error(
    neo4j_settings: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new"""
    use_store(monkeypatch, neo4j_settings)
    monkeypatch.setenv("NOESIS_KNOWLEDGE_SPACE", "default")
    _agent(monkeypatch)

    code, envelope = run_json(capsys, AUTO)

    error = _error(envelope)
    assert code == 1
    assert error["code"].startswith("KNOWLEDGE_204")
    assert error["next_steps"]


def test_an_unknown_space_is_a_knowledge_208_error(
    store: Neo4jConnectionSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Kind: new"""
    monkeypatch.setenv("NOESIS_KNOWLEDGE_SPACE", "nowhere")
    _agent(monkeypatch)

    code, envelope = run_json(capsys, AUTO)

    assert code == 1 and _error(envelope)["code"].startswith("KNOWLEDGE_208")
