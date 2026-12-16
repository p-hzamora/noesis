"""Finds the records a new text duplicates or resembles; shared by `remember` and auto-approve."""

from collections.abc import Sequence

from noesis.bounded_context.knowledge.application.dtos import (
    ReconciledRecordDto,
    ReconciliationDto,
    RecordDto,
)
from noesis.bounded_context.knowledge.application.ports.read_repositories import (
    IRecordReadRepository,
)
from noesis.bounded_context.knowledge.domain.services import TextOverlapPolicy
from noesis.bounded_context.knowledge.domain.value_objects import (
    AuthorityLabelEnum,
    RecordId,
    SpaceId,
)
from noesis.exceptions import AppException
from noesis.shared_kernel.contracts.ports.knowledge import IRelatedRecordFinder
from noesis.shared_kernel.contracts.retrieval import RecordSearchHitContract
from noesis.utils import FrozenObject

DUPLICATE_THRESHOLD: float = 0.8
RELATED_THRESHOLD: float = 0.3
LOOKUP_HITS: int = 10
QUERY_BODY_CHARACTERS: int = 200
SEMANTIC_DEGRADED_WARNING: str = (
    "The semantic index is not queryable; only lexical matches were checked."
)


class AcceptedInRun(FrozenObject):
    """A record the running command already accepted (or would accept), not yet in the index.

    Attributes:
        record_id: The record.
        text: Its title and body, the way the candidate text is built.
    """

    record_id: RecordId
    text: str


class ReconciliationOutcome(FrozenObject):
    """A reconciliation and whether the lookup could answer.

    Attributes:
        reconciliation: Duplicates, related records and warnings.
        lookup_available: False when the finder failed or reported `unavailable`.
    """

    reconciliation: ReconciliationDto
    lookup_available: bool


class RecordReconciler:
    """Asks the related-record finder, scores each hit against the text and bands it."""

    def __init__(
        self,
        *,
        finder: IRelatedRecordFinder,
        records: IRecordReadRepository,
        duplicate_threshold: float = DUPLICATE_THRESHOLD,
        related_threshold: float = RELATED_THRESHOLD,
    ) -> None:
        self._finder: IRelatedRecordFinder = finder
        self._records: IRecordReadRepository = records
        self._duplicate: float = duplicate_threshold
        self._related: float = related_threshold

    async def reconcile(
        self,
        *,
        title: str | None,
        body: str,
        record_type: str,
        space_id: SpaceId,
        project_key: str | None,
        also_authoritative: Sequence[AcceptedInRun] = (),
    ) -> ReconciliationOutcome:
        """Duplicates and related records; a lookup that cannot answer is a warning.

        Args:
            title: Title of the new record; None for an experience.
            body: Its text.
            record_type: `knowledge` or `experience`; only a hit of this type is a duplicate.
            space_id: The active space.
            project_key: The project to search, besides space-wide records.
            also_authoritative: Records accepted earlier in this run that the index may not show;
                scored against the same thresholds.
        """
        text: str = f"{title or ''} {body}".strip()
        query: str = f"{title or ''} {body[:QUERY_BODY_CHARACTERS]}".strip()
        try:
            found: RecordSearchHitContract = await self._finder.find(
                query, space_id=space_id.value, project_key=project_key, limit=LOOKUP_HITS
            )
        except AppException as error:
            return ReconciliationOutcome(
                reconciliation=self._with_run(
                    ReconciliationDto(
                        warnings=(
                            f"Similar-record lookup unavailable ({error.error_code}); "
                            "nothing was checked for duplicates.",
                        )
                    ),
                    text,
                    also_authoritative,
                ),
                lookup_available=False,
            )
        duplicates: list[ReconciledRecordDto] = []
        related: list[ReconciledRecordDto] = []
        for hit in found.hits:
            record: RecordDto | None = await self._records.get_by_id(
                RecordId(value=hit.record_id), space_id=space_id
            )
            if record is None:
                continue
            score: float = round(TextOverlapPolicy.score(text, _record_text(record)), 3)
            item = ReconciledRecordDto(
                id=hit.record_id, score=score, authority=hit.authority, title=hit.title
            )
            if score >= self._duplicate and hit.record_type == record_type:
                duplicates.append(item)
            elif score >= self._related:
                related.append(item)
        warnings: tuple[str, ...] = (
            (SEMANTIC_DEGRADED_WARNING,)
            if found.semantic_state in ("absent", "unavailable")
            else ()
        )
        reconciliation: ReconciliationDto = ReconciliationDto(
            duplicates=tuple(sorted(duplicates, key=_best_first)),
            related=tuple(sorted(related, key=_best_first)),
            warnings=warnings,
        )
        return ReconciliationOutcome(
            reconciliation=self._with_run(reconciliation, text, also_authoritative),
            lookup_available=found.semantic_state != "unavailable",
        )

    def _with_run(
        self, reconciliation: ReconciliationDto, text: str, accepted: Sequence[AcceptedInRun]
    ) -> ReconciliationDto:
        """Add the records accepted earlier in the run, banded like any other hit."""
        if not accepted:
            return reconciliation
        duplicates: list[ReconciledRecordDto] = list(reconciliation.duplicates)
        related: list[ReconciledRecordDto] = list(reconciliation.related)
        for earlier in accepted:
            score: float = round(TextOverlapPolicy.score(text, earlier.text), 3)
            item = ReconciledRecordDto(
                id=earlier.record_id.value,
                score=score,
                authority=AuthorityLabelEnum.AUTHORITATIVE.value,
            )
            if score >= self._duplicate:
                duplicates.append(item)
            elif score >= self._related:
                related.append(item)
        return reconciliation.model_copy(
            update={
                "duplicates": tuple(sorted(duplicates, key=_best_first)),
                "related": tuple(sorted(related, key=_best_first)),
            }
        )


def _best_first(item: ReconciledRecordDto) -> float:
    return -item.score


def _record_text(record: RecordDto) -> str:
    if record.revision is not None:
        return f"{record.revision.title} {record.revision.body or ''}".strip()
    return record.body or ""
