"""Which proposed Knowledge an agent may promote without asking a person."""

from typing import ClassVar

from noesis.bounded_context.knowledge.domain.services.review_authority_policy import (
    ReviewAuthorityPolicy,
)
from noesis.bounded_context.knowledge.domain.value_objects import (
    AUTO_APPROVAL_ACTOR,
    AutoApprovalCandidate,
    AutoApprovalReasonEnum,
    AutoApprovalVerdict,
    OwnershipEnum,
    SimilarityBandEnum,
    SimilarRecord,
)


class AutoApprovalPolicy:
    """Judges one candidate: accept it, skip it, or report that it would revise a record.

    Every applicable skip reason is listed in precedence order (the first is primary):
    migrated origin, scope, subtype, source, content, contradiction, lookup, duplicate. With no
    skip reason, a related authoritative record gives `revise`, otherwise `accept`.
    """

    ALLOWED_SUBTYPES: ClassVar[frozenset[str]] = frozenset(
        {"decision", "gotcha", "convention", "howto"}
    )
    MIGRATED_ORIGIN_TAG: ClassVar[str] = "origin:migrated"

    @staticmethod
    def judge(candidate: AutoApprovalCandidate) -> AutoApprovalVerdict:
        """The verdict for `candidate`; pure and deterministic."""
        duplicates: list[SimilarRecord] = [
            item for item in candidate.similar if item.band is SimilarityBandEnum.DUPLICATE
        ]
        reasons: list[AutoApprovalReasonEnum] = [
            reason
            for reason, applies in (
                (
                    AutoApprovalReasonEnum.MIGRATED_ORIGIN,
                    AutoApprovalPolicy.MIGRATED_ORIGIN_TAG in candidate.tags,
                ),
                (
                    AutoApprovalReasonEnum.SCOPE_REQUIRES_USER,
                    not ReviewAuthorityPolicy.may_decide(
                        AUTO_APPROVAL_ACTOR, [candidate.applicability]
                    ),
                ),
                (
                    AutoApprovalReasonEnum.SUBTYPE_NOT_ALLOWED,
                    candidate.subtype.value not in AutoApprovalPolicy.ALLOWED_SUBTYPES,
                ),
                (AutoApprovalReasonEnum.INVALID_SOURCE, not candidate.source_kinds),
                (AutoApprovalReasonEnum.EMPTY_CONTENT, AutoApprovalPolicy._is_empty(candidate)),
                (AutoApprovalReasonEnum.CONFLICT, candidate.has_live_contradiction),
                (AutoApprovalReasonEnum.LOOKUP_UNAVAILABLE, not candidate.lookup_available),
                (AutoApprovalReasonEnum.DUPLICATE, bool(duplicates)),
            )
            if applies
        ]
        if reasons:
            if duplicates:
                best: SimilarRecord = max(duplicates, key=lambda item: item.score)
                return AutoApprovalVerdict.skipped(
                    *reasons, existing_id=best.record_id, score=best.score
                )
            return AutoApprovalVerdict.skipped(*reasons)
        if candidate.similar:
            closest: SimilarRecord = max(candidate.similar, key=lambda item: item.score)
            return AutoApprovalVerdict.revise(closest.record_id, closest.score)
        return AutoApprovalVerdict.accepted()

    @staticmethod
    def _is_empty(candidate: AutoApprovalCandidate) -> bool:
        """A blank title, or a graph-owned blank body (a file-owned record is judged on its title)."""
        if not candidate.title.strip():
            return True
        return candidate.ownership is OwnershipEnum.GRAPH and not (candidate.body or "").strip()
