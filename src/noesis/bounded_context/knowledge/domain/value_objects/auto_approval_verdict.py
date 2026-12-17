"""The outcome of judging one candidate for auto-approval."""

from typing import Self

from pydantic import model_validator

from noesis.bounded_context.knowledge.domain.value_objects.enums import (
    AutoApprovalReasonEnum,
    AutoApprovalVerdictEnum,
)
from noesis.bounded_context.knowledge.domain.value_objects.record_id import RecordId
from noesis.exceptions import InvalidRecordError
from noesis.shared_kernel.domain.value_objects import ValueObject


class AutoApprovalVerdict(ValueObject):
    """A verdict, its reasons and the authoritative record it concerns, when any.

    Attributes:
        verdict: `accept`, `skip` or `revise`.
        reasons: Never empty; the first is the primary one.
        existing_id: The matching authoritative record (duplicate or revise).
        score: Its similarity; set together with `existing_id`.
    """

    verdict: AutoApprovalVerdictEnum
    reasons: tuple[AutoApprovalReasonEnum, ...]
    existing_id: RecordId | None = None
    score: float | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if not self.reasons:
            raise InvalidRecordError("A verdict needs at least one reason.")
        if (self.existing_id is None) != (self.score is None):
            raise InvalidRecordError("A verdict sets the matching record and its score together.")
        clean: bool = AutoApprovalReasonEnum.CLEAN in self.reasons
        if clean and (
            self.verdict is not AutoApprovalVerdictEnum.ACCEPT
            or self.reasons != (AutoApprovalReasonEnum.CLEAN,)
        ):
            raise InvalidRecordError("`clean` is the sole reason of an accept.")
        if self.verdict is AutoApprovalVerdictEnum.ACCEPT and not clean:
            raise InvalidRecordError("An accept has the sole reason `clean`.")
        if self.verdict is AutoApprovalVerdictEnum.REVISE and self.reasons != (
            AutoApprovalReasonEnum.MODIFIES_AUTHORITATIVE,
        ):
            raise InvalidRecordError("A revise has the sole reason `modifies_authoritative`.")
        return self

    @classmethod
    def accepted(cls) -> Self:
        """The record may be promoted."""
        return cls(verdict=AutoApprovalVerdictEnum.ACCEPT, reasons=(AutoApprovalReasonEnum.CLEAN,))

    @classmethod
    def skipped(
        cls,
        *reasons: AutoApprovalReasonEnum,
        existing_id: RecordId | None = None,
        score: float | None = None,
    ) -> Self:
        """The record is left for a person, for these reasons (first is primary)."""
        return cls(
            verdict=AutoApprovalVerdictEnum.SKIP,
            reasons=reasons,
            existing_id=existing_id,
            score=score,
        )

    @classmethod
    def revise(cls, existing_id: RecordId, score: float) -> Self:
        """The record would modify an authoritative one; only reported."""
        return cls(
            verdict=AutoApprovalVerdictEnum.REVISE,
            reasons=(AutoApprovalReasonEnum.MODIFIES_AUTHORITATIVE,),
            existing_id=existing_id,
            score=score,
        )
