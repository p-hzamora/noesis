"""AutoApprovalVerdict validator rules, the factory methods and the new enums (contract section 2)."""

import pytest
from tests.support.auto_approve_fakes import ENUMS, VERDICT, load

from noesis.bounded_context.knowledge.domain.value_objects import RecordId
from noesis.exceptions.knowledge_errors import InvalidRecordError

pytestmark = pytest.mark.unit

EXISTING = RecordId(value="0" * 25 + "9")


def verdict_class() -> type:
    """`AutoApprovalVerdict`, imported inside the test."""
    return load(VERDICT, "AutoApprovalVerdict")  # type: ignore[no-any-return]


def build(verdict: str, reasons: tuple[str, ...], **extra: object) -> object:
    """A verdict built through the constructor, from plain strings."""
    return verdict_class()(
        verdict=load(ENUMS, "AutoApprovalVerdictEnum")(verdict),
        reasons=tuple(load(ENUMS, "AutoApprovalReasonEnum")(r) for r in reasons),
        **extra,
    )


def test_the_enums_have_exactly_the_contract_members() -> None:
    """Kind: new"""
    assert {m.value for m in load(ENUMS, "AutoApprovalVerdictEnum")} == {"accept", "skip", "revise"}
    assert {m.value for m in load(ENUMS, "AutoApprovalReasonEnum")} == {
        "clean",
        "migrated_origin",
        "scope_requires_user",
        "subtype_not_allowed",
        "invalid_source",
        "empty_content",
        "conflict",
        "lookup_unavailable",
        "duplicate",
        "modifies_authoritative",
        "revision_conflict",
    }
    assert {m.value for m in load(ENUMS, "SimilarityBandEnum")} == {"duplicate", "related"}
    assert load(ENUMS, "DecisionBasisEnum").AUTO_APPROVAL.value == "auto_approval"


def test_accepted_is_an_accept_with_the_single_reason_clean() -> None:
    """Kind: new"""
    verdict = verdict_class().accepted()

    assert verdict.verdict == "accept" and tuple(verdict.reasons) == ("clean",)
    assert verdict.existing_id is None and verdict.score is None


def test_skipped_keeps_the_reasons_in_order() -> None:
    """Kind: new"""
    reasons = [load(ENUMS, "AutoApprovalReasonEnum")(r) for r in ("conflict", "lookup_unavailable")]

    verdict = verdict_class().skipped(*reasons)

    assert verdict.verdict == "skip"
    assert tuple(verdict.reasons) == ("conflict", "lookup_unavailable")


def test_revise_names_the_modified_record_and_the_score() -> None:
    """Kind: new"""
    verdict = verdict_class().revise(EXISTING, 0.5)

    assert verdict.verdict == "revise"
    assert tuple(verdict.reasons) == ("modifies_authoritative",)
    assert (verdict.existing_id, verdict.score) == (EXISTING, 0.5)


@pytest.mark.parametrize(
    ("verdict", "reasons", "extra"),
    [
        pytest.param("skip", (), {}, id="no-reasons"),
        pytest.param("skip", ("duplicate",), {"existing_id": EXISTING}, id="id-without-score"),
        pytest.param("skip", ("duplicate",), {"score": 0.9}, id="score-without-id"),
        pytest.param("skip", ("clean",), {}, id="clean-on-skip"),
        pytest.param("accept", ("clean", "duplicate"), {}, id="clean-not-sole"),
        pytest.param(
            "revise",
            ("duplicate",),
            {"existing_id": EXISTING, "score": 0.5},
            id="revise-wrong-reason",
        ),
        pytest.param(
            "revise",
            ("modifies_authoritative", "conflict"),
            {"existing_id": EXISTING, "score": 0.5},
            id="revise-two-reasons",
        ),
    ],
)
def test_invalid_verdicts_are_rejected(
    verdict: str, reasons: tuple[str, ...], extra: dict[str, object]
) -> None:
    """Kind: new"""
    verdict_enum = load(ENUMS, "AutoApprovalVerdictEnum")(verdict)
    reason_enums = tuple(load(ENUMS, "AutoApprovalReasonEnum")(r) for r in reasons)
    cls = verdict_class()

    with pytest.raises(InvalidRecordError):
        cls(verdict=verdict_enum, reasons=reason_enums, **extra)


def test_a_skip_may_carry_an_existing_record_with_its_score() -> None:
    """Kind: new"""
    verdict = build("skip", ("duplicate",), existing_id=EXISTING, score=0.9)

    assert verdict.existing_id == EXISTING and verdict.score == 0.9  # type: ignore[attr-defined]
