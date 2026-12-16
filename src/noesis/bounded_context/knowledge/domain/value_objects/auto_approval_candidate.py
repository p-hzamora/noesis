"""What auto-approval knows about one proposed Knowledge record."""

from noesis.bounded_context.knowledge.domain.value_objects.applicability import Applicability
from noesis.bounded_context.knowledge.domain.value_objects.enums import (
    OwnershipEnum,
    SourceKindEnum,
)
from noesis.bounded_context.knowledge.domain.value_objects.record_id import RecordId
from noesis.bounded_context.knowledge.domain.value_objects.similar_record import SimilarRecord
from noesis.bounded_context.knowledge.domain.value_objects.slug import Slug
from noesis.shared_kernel.domain.value_objects import ValueObject


class AutoApprovalCandidate(ValueObject):
    """The facts the auto-approval policy judges.

    Attributes:
        record_id: The proposed Knowledge.
        title: Head-revision title.
        body: Head-revision text; None when a file owns the text.
        ownership: Who owns the text.
        subtype: The record's subtype.
        applicability: Where the record applies.
        source_kinds: Kind of each source the head revision cites.
        has_live_contradiction: A proposed or accepted `contradicts` assertion involves it.
        tags: The record's tags (`origin:migrated` marks a migrated record).
        similar: Authoritative records found alike it.
        lookup_available: False when the similar-record lookup could not answer.
    """

    record_id: RecordId
    title: str
    body: str | None
    ownership: OwnershipEnum
    subtype: Slug
    applicability: Applicability
    source_kinds: tuple[SourceKindEnum, ...]
    has_live_contradiction: bool
    tags: tuple[str, ...] = ()
    similar: tuple[SimilarRecord, ...] = ()
    lookup_available: bool = True
