"""AutoApprovalPolicy.judge: verdicts and reasons of the auto-approve rule table (contract section 2).

Pure domain, no fakes. The new modules are imported inside `tests.support.auto_approve_fakes`
helpers, so every test is collected and fails at its first use of the missing behaviour.
"""

import importlib
from types import ModuleType

import pytest
from tests.support.auto_approve_fakes import (
    ACME_ID,
    ACTOR,
    OTHER_ID,
    POLICY,
    RECONCILER,
    REMEMBER,
    candidate,
    judge,
    load,
    similar,
)
from tests.support.knowledge_support import AGENT

from noesis.bounded_context.knowledge.domain.services.review_authority_policy import (
    ReviewAuthorityPolicy,
)
from noesis.bounded_context.knowledge.domain.value_objects import (
    Applicability,
    OwnershipEnum,
    Slug,
    SourceKindEnum,
)

pytestmark = pytest.mark.unit

ID_KEXIST = "0" * 25 + "E"
ID_A = "0" * 25 + "A"
ID_B = "0" * 25 + "B"
ID_D = "0" * 25 + "D"
ID_R = "0" * 25 + "R"

FULL_ORDER = (
    "migrated_origin",
    "scope_requires_user",
    "subtype_not_allowed",
    "invalid_source",
    "empty_content",
    "conflict",
    "lookup_unavailable",
    "duplicate",
)


def test_clean_record_is_accepted() -> None:
    """Kind: new"""
    verdict = judge()

    assert verdict.verdict == "accept"
    assert tuple(verdict.reasons) == ("clean",)
    assert verdict.existing_id is None and verdict.score is None


@pytest.mark.parametrize("subtype", ["decision", "gotcha", "convention", "howto"])
def test_every_allowed_subtype_is_accepted(subtype: str) -> None:
    """Kind: new"""
    assert judge(subtype=Slug(value=subtype)).verdict == "accept"


def test_allowed_subtypes_are_exactly_the_four_of_the_spec() -> None:
    """Kind: new"""
    assert (
        frozenset({"decision", "gotcha", "convention", "howto"})
        == load(POLICY, "AutoApprovalPolicy").ALLOWED_SUBTYPES
    )
    assert load(POLICY, "AutoApprovalPolicy").MIGRATED_ORIGIN_TAG == "origin:migrated"


def test_an_agent_session_only_source_may_be_accepted() -> None:
    """Kind: new. Coordinator Q-001: no stricter provenance gate than "at least one source"."""
    assert judge(source_kinds=(SourceKindEnum.AGENT_SESSION,)).verdict == "accept"


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        pytest.param({"tags": ("origin:migrated",)}, "migrated_origin", id="migrated"),
        pytest.param({"applicability": Applicability()}, "scope_requires_user", id="space-wide"),
        pytest.param({"subtype": Slug(value="preference")}, "subtype_not_allowed", id="subtype"),
        pytest.param({"source_kinds": ()}, "invalid_source", id="no-source"),
        pytest.param({"title": "   "}, "empty_content", id="blank-title"),
        pytest.param({"body": "  \n"}, "empty_content", id="graph-blank-body"),
        pytest.param({"body": None}, "empty_content", id="graph-no-body"),
        pytest.param({"has_live_contradiction": True}, "conflict", id="conflict"),
        pytest.param({"lookup_available": False}, "lookup_unavailable", id="lookup"),
    ],
)
def test_each_skip_rule_alone_skips_with_its_single_reason(
    overrides: dict[str, object], reason: str
) -> None:
    """Kind: new"""
    if overrides.get("subtype") == "preference":
        overrides = {"subtype": Slug(value="preference")}

    verdict = judge(**overrides)

    assert verdict.verdict == "skip"
    assert tuple(verdict.reasons) == (reason,)
    assert verdict.existing_id is None


def test_a_file_owned_record_is_judged_on_its_title_not_its_body() -> None:
    """Kind: new"""
    assert judge(ownership=OwnershipEnum.FILE, body=None).verdict == "accept"
    assert judge(ownership=OwnershipEnum.FILE, body=None, title=" ").reasons[0] == "empty_content"


@pytest.mark.parametrize("score", [0.8, 0.95, 1.0])
def test_a_duplicate_band_hit_is_skipped_with_the_existing_record(score: float) -> None:
    """Kind: new"""
    verdict = judge(similar=(similar(ID_KEXIST, score, "duplicate"),))

    assert verdict.verdict == "skip"
    assert tuple(verdict.reasons) == ("duplicate",)
    assert verdict.existing_id is not None and verdict.existing_id.value == ID_KEXIST
    assert verdict.score == score


@pytest.mark.parametrize("score", [0.3, 0.55, 0.79])
def test_a_related_band_hit_is_revise_reporting_the_best_match(score: float) -> None:
    """Kind: new. REVISE carries exactly `modifies_authoritative` (contract), never `related`."""
    verdict = judge(similar=(similar(ID_KEXIST, score, "related"),))

    assert verdict.verdict == "revise"
    assert tuple(verdict.reasons) == ("modifies_authoritative",)
    assert verdict.existing_id is not None and verdict.existing_id.value == ID_KEXIST
    assert verdict.score == score


def test_the_policy_trusts_the_band_and_applies_no_threshold_of_its_own() -> None:
    """Kind: new. A 0.95 hit banded related revises; a 0.1 hit banded duplicate skips."""
    assert judge(similar=(similar(ID_A, 0.95, "related"),)).verdict == "revise"
    assert judge(similar=(similar(ID_A, 0.1, "duplicate"),)).verdict == "skip"


def test_the_highest_scoring_duplicate_wins() -> None:
    """Kind: new"""
    verdict = judge(similar=(similar(ID_A, 0.82, "duplicate"), similar(ID_B, 0.95, "duplicate")))

    assert verdict.existing_id is not None and verdict.existing_id.value == ID_B
    assert verdict.score == 0.95


def test_the_highest_scoring_related_record_is_reported() -> None:
    """Kind: new"""
    verdict = judge(similar=(similar(ID_A, 0.4, "related"), similar(ID_B, 0.6, "related")))

    assert verdict.verdict == "revise"
    assert verdict.existing_id is not None and verdict.existing_id.value == ID_B


def test_a_duplicate_outranks_a_related_record() -> None:
    """Kind: new"""
    verdict = judge(similar=(similar(ID_R, 0.7, "related"), similar(ID_D, 0.85, "duplicate")))

    assert verdict.verdict == "skip"
    assert verdict.existing_id is not None and verdict.existing_id.value == ID_D


def test_a_skip_reason_outranks_a_related_hit() -> None:
    """Kind: new. REVISE is only reached when nothing else skips."""
    verdict = judge(has_live_contradiction=True, similar=(similar(ID_R, 0.5, "related"),))

    assert verdict.verdict == "skip"
    assert tuple(verdict.reasons) == ("conflict",)
    assert verdict.existing_id is None


def test_every_applicable_reason_is_listed_in_the_documented_order_and_the_first_is_primary() -> (
    None
):
    """Kind: new"""
    kwargs = {
        "tags": ("origin:migrated",),
        "applicability": Applicability(),
        "subtype": Slug(value="preference"),
        "source_kinds": (),
        "title": " ",
        "has_live_contradiction": True,
        "lookup_available": False,
        "similar": (similar(ID_D, 0.9, "duplicate"),),
    }

    first = judge(**kwargs)
    second = judge(**kwargs)

    assert tuple(first.reasons) == FULL_ORDER
    assert first.reasons[0] == "migrated_origin"
    assert first == second
    assert first.existing_id is not None and first.score == 0.9


def test_judging_is_pure_and_leaves_the_candidate_unchanged() -> None:
    """Kind: new"""
    subject = candidate(similar=(similar(ID_D, 0.9, "duplicate"),))
    before = subject.model_copy(deep=True)

    load(POLICY, "AutoApprovalPolicy").judge(subject)

    assert subject == before


# --- the actor and the authority matrix -----------------------------------------------------------


def test_the_auto_approval_actor_is_the_agent_named_auto_approve() -> None:
    """Kind: new"""
    actor = load(ACTOR, "AUTO_APPROVAL_ACTOR")

    assert (actor.kind.value, actor.name) == ("agent", "auto-approve")


ACME = Applicability(project_id=ACME_ID)
OTHER = Applicability(project_id=OTHER_ID)


@pytest.mark.parametrize(
    ("governing", "allowed"),
    [
        pytest.param([ACME], True, id="one-project"),
        pytest.param([ACME, ACME], True, id="same-project-twice"),
        pytest.param([Applicability()], False, id="space-wide"),
        pytest.param([ACME, OTHER], False, id="two-projects"),
        pytest.param([ACME, Applicability()], False, id="project-and-space-wide"),
    ],
)
def test_review_authority_lets_the_auto_approval_actor_decide_one_project_only(
    governing: list[Applicability], allowed: bool
) -> None:
    """Kind: new. Pins the matrix the policy relies on (contract F6)."""
    actor = load(ACTOR, "AUTO_APPROVAL_ACTOR")

    assert ReviewAuthorityPolicy.may_decide(actor, governing) is allowed


def test_the_auto_approval_actor_is_treated_like_any_agent() -> None:
    """Kind: new"""
    actor = load(ACTOR, "AUTO_APPROVAL_ACTOR")

    for governing in ([ACME], [Applicability()], [ACME, OTHER]):
        assert ReviewAuthorityPolicy.may_decide(
            actor, governing
        ) == ReviewAuthorityPolicy.may_decide(AGENT, governing)


# --- thresholds live in the application, once ----------------------------------------------------


def test_thresholds_are_defined_in_the_reconciler_and_remember_reuses_the_same_objects() -> None:
    """Kind: new"""
    reconciler = importlib_module(RECONCILER)
    remember = importlib_module(REMEMBER)

    assert (reconciler.DUPLICATE_THRESHOLD, reconciler.RELATED_THRESHOLD) == (0.8, 0.3)
    assert remember.DUPLICATE_THRESHOLD is reconciler.DUPLICATE_THRESHOLD
    assert remember.RELATED_THRESHOLD is reconciler.RELATED_THRESHOLD


def importlib_module(name: str) -> ModuleType:
    """Import `name` now (inside the test, so a missing module fails the test, not the collection)."""
    return importlib.import_module(name)
