"""auto_approval_mapper: reconciliation to similar records, facts to candidate, verdict to item DTO."""

import pytest
from tests.support.auto_approve_fakes import (
    BASE,
    DTOS,
    ENUMS,
    MAPPER,
    RELATED,
    VERDICT,
    load,
    make_world,
)

from noesis.bounded_context.knowledge.domain.value_objects import (
    OwnershipEnum,
    RecordId,
    RecordStatusEnum,
    SourceKindEnum,
)

pytestmark = pytest.mark.unit


def facts(**overrides: object) -> object:
    """An `AutoApprovalFactsDto` for graph-owned knowledge in project `acme`."""
    values: dict[str, object] = {
        "id": "0" * 25 + "1",
        "title": "Retry policy",
        "body": "Use retries.",
        "ownership": "graph",
        "subtype": "decision",
        "head_revision": 3,
        "project_id": "0" * 25 + "7",
        "project_key": "acme",
        "tags": ("area:retries", "origin:migrated"),
        "source_kinds": ("commit", "agent_session"),
        "has_live_contradiction": True,
    }
    return load(DTOS, "AutoApprovalFactsDto")(**{**values, **overrides})


async def test_to_similar_records_keeps_authoritative_hits_only_with_their_band() -> None:
    """Kind: new"""
    world = await make_world()
    related = await world.seed("related-base", BASE, status=RecordStatusEnum.ACCEPTED)
    duplicate = await world.seed("dup-base", RELATED, status=RecordStatusEnum.ACCEPTED)
    twin = await world.seed("proposed-twin", RELATED)  # same text, but proposed: not authoritative
    outcome = await world.reconciler().reconcile(
        title=RELATED[0],
        body=RELATED[1],
        record_type="knowledge",
        space_id=world.env.space_id,
        project_key="acme",
    )

    found = load(MAPPER, "to_similar_records")(outcome.reconciliation)

    assert {s.record_id.value: str(s.band) for s in found} == {
        duplicate.value: "duplicate",
        related.value: "related",
    }
    assert twin.value not in {s.record_id.value for s in found}
    assert all(0.0 <= s.score <= 1.0 for s in found)
    assert {s.record_id.value: s.score for s in found}[duplicate.value] == 1.0


def test_to_candidate_copies_the_facts_and_passes_the_lookup_state_through() -> None:
    """Kind: new"""
    similar = ()

    candidate = load(MAPPER, "to_candidate")(facts(), similar, False)

    assert candidate.record_id == RecordId(value="0" * 25 + "1")
    assert (candidate.title, candidate.body) == ("Retry policy", "Use retries.")
    assert candidate.ownership is OwnershipEnum.GRAPH
    assert candidate.subtype.value == "decision"
    assert candidate.applicability.project_id == RecordId(value="0" * 25 + "7")
    assert candidate.tags == ("area:retries", "origin:migrated")
    assert candidate.source_kinds == (SourceKindEnum.COMMIT, SourceKindEnum.AGENT_SESSION)
    assert candidate.has_live_contradiction is True
    assert candidate.similar == () and candidate.lookup_available is False


def test_to_candidate_of_a_space_wide_file_owned_record() -> None:
    """Kind: new"""
    candidate = load(MAPPER, "to_candidate")(
        facts(
            ownership="file", body=None, project_id=None, project_key=None, tags=(), source_kinds=()
        ),
        (),
        True,
    )

    assert candidate.ownership is OwnershipEnum.FILE and candidate.body is None
    assert candidate.applicability.project_id is None
    assert candidate.source_kinds == () and candidate.lookup_available is True


def test_to_item_dto_of_an_accept_carries_the_decision_seq() -> None:
    """Kind: new"""
    verdict = load(VERDICT, "AutoApprovalVerdict").accepted()

    item = load(MAPPER, "to_item_dto")(facts(), verdict, decision_seq=1)

    assert (item.id, item.title, item.head_revision) == ("0" * 25 + "1", "Retry policy", 3)
    assert (item.verdict, tuple(item.reasons)) == ("accept", ("clean",))
    assert (item.existing_id, item.score, item.decision_seq, item.replayed) == (
        None,
        None,
        1,
        False,
    )


def test_to_item_dto_of_a_skip_reports_the_existing_record_and_has_no_decision() -> None:
    """Kind: new"""
    reason = load(ENUMS, "AutoApprovalReasonEnum")("duplicate")
    verdict_cls = load(VERDICT, "AutoApprovalVerdict")
    verdict = verdict_cls(
        verdict=load(ENUMS, "AutoApprovalVerdictEnum")("skip"),
        reasons=(reason,),
        existing_id=RecordId(value="0" * 25 + "9"),
        score=0.9,
    )

    item = load(MAPPER, "to_item_dto")(facts(), verdict, decision_seq=None)

    assert (item.verdict, tuple(item.reasons)) == ("skip", ("duplicate",))
    assert (item.existing_id, item.score, item.decision_seq) == ("0" * 25 + "9", 0.9, None)


def test_to_item_dto_marks_a_replayed_accept() -> None:
    """Kind: new"""
    item = load(MAPPER, "to_item_dto")(
        facts(), load(VERDICT, "AutoApprovalVerdict").accepted(), decision_seq=2, replayed=True
    )

    assert item.replayed is True and item.decision_seq == 2


def test_to_item_dto_of_a_revise() -> None:
    """Kind: new"""
    verdict = load(VERDICT, "AutoApprovalVerdict").revise(RecordId(value="0" * 25 + "9"), 0.5)

    item = load(MAPPER, "to_item_dto")(facts(), verdict, decision_seq=None)

    assert (item.verdict, tuple(item.reasons)) == ("revise", ("modifies_authoritative",))
    assert (item.existing_id, item.score) == ("0" * 25 + "9", 0.5)
