"""Anti-corruption mapper from auto-approval DTOs to the domain model and back."""

from noesis.bounded_context.knowledge.application.dtos import (
    AutoApprovalFactsDto,
    AutoApproveItemDto,
    ReconciledRecordDto,
    ReconciliationDto,
)
from noesis.bounded_context.knowledge.domain.value_objects import (
    Applicability,
    AuthorityLabelEnum,
    AutoApprovalCandidate,
    AutoApprovalVerdict,
    OwnershipEnum,
    RecordId,
    SimilarityBandEnum,
    SimilarRecord,
    Slug,
    SourceKindEnum,
    Tag,
)


def to_similar_records(reconciliation: ReconciliationDto) -> tuple[SimilarRecord, ...]:
    """The authoritative duplicates and related records, best match first; others are dropped."""
    similar: list[SimilarRecord] = [
        *_banded(reconciliation.duplicates, SimilarityBandEnum.DUPLICATE),
        *_banded(reconciliation.related, SimilarityBandEnum.RELATED),
    ]
    return tuple(similar)


def to_candidate(
    facts: AutoApprovalFactsDto, similar: tuple[SimilarRecord, ...], lookup_available: bool
) -> AutoApprovalCandidate:
    """The candidate the policy judges."""
    return AutoApprovalCandidate(
        record_id=RecordId(value=facts.id),
        title=facts.title,
        body=facts.body,
        ownership=OwnershipEnum(facts.ownership),
        subtype=Slug(value=facts.subtype),
        applicability=Applicability(
            project_id=RecordId(value=facts.project_id) if facts.project_id else None,
            tags=frozenset(Tag(value=tag) for tag in facts.tags),
        ),
        source_kinds=tuple(SourceKindEnum(kind) for kind in facts.source_kinds),
        has_live_contradiction=facts.has_live_contradiction,
        tags=facts.tags,
        similar=similar,
        lookup_available=lookup_available,
    )


def to_item_dto(
    facts: AutoApprovalFactsDto,
    verdict: AutoApprovalVerdict,
    *,
    decision_seq: int | None,
    replayed: bool = False,
) -> AutoApproveItemDto:
    """The item the result reports for one record."""
    return AutoApproveItemDto(
        id=facts.id,
        title=facts.title,
        head_revision=facts.head_revision,
        verdict=verdict.verdict.value,
        reasons=tuple(reason.value for reason in verdict.reasons),
        existing_id=verdict.existing_id.value if verdict.existing_id else None,
        score=verdict.score,
        decision_seq=decision_seq,
        replayed=replayed,
    )


def _banded(
    items: tuple[ReconciledRecordDto, ...], band: SimilarityBandEnum
) -> list[SimilarRecord]:
    return [
        SimilarRecord(record_id=RecordId(value=item.id), score=item.score, band=band)
        for item in items
        if item.authority == AuthorityLabelEnum.AUTHORITATIVE.value
    ]
