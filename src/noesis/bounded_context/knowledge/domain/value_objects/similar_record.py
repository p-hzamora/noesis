"""An authoritative record found alike a candidate."""

from noesis.bounded_context.knowledge.domain.value_objects.enums import SimilarityBandEnum
from noesis.bounded_context.knowledge.domain.value_objects.record_id import RecordId
from noesis.shared_kernel.domain.value_objects import ValueObject


class SimilarRecord(ValueObject):
    """One authoritative record near a candidate; the mapper drops every other authority.

    Attributes:
        record_id: The authoritative record.
        score: Lexical overlap with the candidate, 0..1.
        band: `duplicate` or `related`, as banded by the reconciler (the policy holds no thresholds).
    """

    record_id: RecordId
    score: float
    band: SimilarityBandEnum
