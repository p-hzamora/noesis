"""Accept several proposed records in one call, each through its own accept handler."""

from pydantic import Field

from noesis.bounded_context.knowledge.application.dtos import (
    AcceptCountsDto,
    AcceptItemDto,
    AcceptManyResultDto,
    AcceptResultDto,
    ReviewStateDto,
)
from noesis.bounded_context.knowledge.application.handlers.commands.accept_assertion_handler import (
    AcceptAssertionCommand,
    AcceptAssertionHandler,
)
from noesis.bounded_context.knowledge.application.handlers.commands.accept_knowledge_handler import (
    AcceptKnowledgeCommand,
    AcceptKnowledgeHandler,
)
from noesis.bounded_context.knowledge.application.handlers.queries.get_review_states_handler import (
    GetReviewStatesHandler,
    GetReviewStatesQuery,
)
from noesis.bounded_context.knowledge.application.services.review_support import (
    RERUN_HINT,
    reviewable_state,
)
from noesis.bounded_context.knowledge.domain.value_objects import (
    Actor,
    Key,
    RecordId,
    RecordTypeEnum,
)
from noesis.exceptions import (
    AppException,
    InfrastructureException,
    InvalidRecordError,
    ReviewAcceptIncompleteError,
    SpaceNotFoundError,
    StoreNotInitialisedError,
)
from noesis.shared_kernel.application.handlers import IHandler
from noesis.shared_kernel.domain import JsonValue
from noesis.utils import FrozenObject

ACCEPTED: str = "accepted"
WOULD_ACCEPT: str = "would_accept"
FAILED: str = "failed"
_FAILURE_FIELDS: frozenset[str] = frozenset({"code", "message", "next_steps"})
_SUCCESS_FIELDS: frozenset[str] = frozenset(
    {"type", "status", "pinned_revision", "decision_seq", "basis", "effects", "conflicts"}
    | {"applied", "replayed"}
)
_RUN_STOPPERS: tuple[type[AppException], ...] = (
    InfrastructureException,
    StoreNotInitialisedError,
    SpaceNotFoundError,
)
"""Errors that would hit every record: the run stops instead of trying the next one."""


class AcceptTarget(FrozenObject):
    """One record to accept.

    Attributes:
        record_id: The knowledge or assertion.
        expected_revision: Knowledge: the head revision the reviewer judged. Ignored for an
            assertion.
    """

    record_id: RecordId
    expected_revision: int | None = Field(default=None, ge=1)


class AcceptRecordsCommand(FrozenObject):
    """Accept one or more proposed records, in the order given.

    Attributes:
        space_key: Key of the active space.
        actor: Who decides.
        targets: The records; at least one, no id twice.
        reason: Why; applies to every record.
        apply: False for a preview: every check runs, nothing is written.
        idempotency_key: Explicit key; only with one record. Otherwise each accept derives its own.
    """

    space_key: Key
    actor: Actor
    targets: tuple[AcceptTarget, ...] = Field(min_length=1)
    reason: str | None = None
    apply: bool = False
    idempotency_key: str | None = None


class AcceptRecordsHandler(IHandler[AcceptRecordsCommand, AcceptManyResultDto]):
    """Dispatches each record to the knowledge or assertion accept; one unit of work each."""

    def __init__(
        self,
        *,
        accept_knowledge: AcceptKnowledgeHandler,
        accept_assertion: AcceptAssertionHandler,
        review_states: GetReviewStatesHandler,
    ) -> None:
        self._accept_knowledge: AcceptKnowledgeHandler = accept_knowledge
        self._accept_assertion: AcceptAssertionHandler = accept_assertion
        self._review_states: GetReviewStatesHandler = review_states

    async def handle(self, action: AcceptRecordsCommand) -> AcceptManyResultDto:
        """Accept (or preview) each record; a record-level failure does not stop the others.

        Raises:
            InvalidRecordError: A record twice, or an explicit key with several records.
            StoreNotInitialisedError: A required schema step is not applied.
            SpaceNotFoundError: The space key is unknown.
            InfrastructureException: The store failed. With several records the error carries
                `accepted_before_failure`, `accepted_ids` and `stopped_at` in its metadata.
            ReviewAcceptIncompleteError: Several records and at least one failed; the metadata
                lists every record's outcome (`applied`, `counts`, `items`).
            AppException: One record and it failed: the accept's own error, unchanged.
        """
        self._check_shape(action)
        states: list[ReviewStateDto] = await self._review_states.handle(
            GetReviewStatesQuery(
                space_key=action.space_key,
                record_ids=tuple(t.record_id for t in action.targets),
            )
        )
        many: bool = len(action.targets) > 1
        items: list[AcceptItemDto] = []
        for target in action.targets:
            try:
                result: AcceptResultDto = await self._accept(action, target, states)
            except AppException as error:
                if isinstance(error, _RUN_STOPPERS):
                    if many:
                        self._annotate_stop(error, action, items, target)
                    raise
                if not many:
                    raise
                items.append(_failed(target.record_id, error))
                continue
            items.append(_accepted(result))
        counts: AcceptCountsDto = AcceptCountsDto(
            requested=len(items),
            accepted=sum(1 for item in items if item.outcome != FAILED),
            failed=sum(1 for item in items if item.outcome == FAILED),
        )
        if counts.failed:
            raise _incomplete(action.apply, counts, items)
        return AcceptManyResultDto(applied=action.apply, counts=counts, items=tuple(items))

    @staticmethod
    def _check_shape(action: AcceptRecordsCommand) -> None:
        ids: list[str] = [t.record_id.value for t in action.targets]
        if len(set(ids)) != len(ids):
            raise InvalidRecordError(
                "A record id appears more than once.",
                {"record_ids": list[JsonValue](ids)},
                next_steps=["Give each record id once."],
            )
        if action.idempotency_key is not None and len(ids) > 1:
            raise InvalidRecordError(
                "An explicit idempotency key applies to one record only.",
                {"record_ids": list[JsonValue](ids)},
                next_steps=["Drop the key (each record derives its own) or accept one record."],
            )

    async def _accept(
        self, action: AcceptRecordsCommand, target: AcceptTarget, states: list[ReviewStateDto]
    ) -> AcceptResultDto:
        state: ReviewStateDto = reviewable_state(states, target.record_id)
        if state.record_type == RecordTypeEnum.KNOWLEDGE:
            return await self._accept_knowledge.handle(
                AcceptKnowledgeCommand(
                    space_key=action.space_key,
                    actor=action.actor,
                    apply=action.apply,
                    idempotency_key=action.idempotency_key,
                    record_id=target.record_id,
                    expected_revision=target.expected_revision,
                    reason=action.reason,
                )
            )
        return await self._accept_assertion.handle(
            AcceptAssertionCommand(
                space_key=action.space_key,
                actor=action.actor,
                apply=action.apply,
                idempotency_key=action.idempotency_key,
                assertion_id=target.record_id,
                reason=action.reason,
            )
        )

    @staticmethod
    def _annotate_stop(
        error: AppException,
        action: AcceptRecordsCommand,
        items: list[AcceptItemDto],
        stopped_at: AcceptTarget,
    ) -> None:
        """Tell the caller what was written before the run stopped.

        The record it stopped at is not listed as undecided: a `supersedes` accept commits
        before its effect runs, so a rerun may replay it.
        """
        written: list[str] = [
            item.id for item in items if item.outcome == ACCEPTED and not item.replayed
        ]
        error.metadata["accepted_before_failure"] = len(written)
        if action.apply:
            error.metadata["accepted_ids"] = list(written)
        error.metadata["stopped_at"] = stopped_at.record_id.value
        error.metadata["items"] = [_metadata(item) for item in items]
        if action.apply:
            error.next_steps = (*error.next_steps, RERUN_HINT)


def _accepted(result: AcceptResultDto) -> AcceptItemDto:
    return AcceptItemDto(
        id=result.id,
        outcome=ACCEPTED if result.applied else WOULD_ACCEPT,
        type=result.type,
        status=result.status,
        pinned_revision=result.pinned_revision,
        decision_seq=result.decision_seq,
        basis=result.basis,
        effects=result.effects,
        conflicts=result.conflicts,
        applied=result.applied,
        replayed=result.replayed,
    )


def _failed(record_id: RecordId, error: AppException) -> AcceptItemDto:
    return AcceptItemDto(
        id=record_id.value,
        outcome=FAILED,
        code=error.error_code,
        message=error.message,
        next_steps=error.next_steps,
    )


def _metadata(item: AcceptItemDto) -> dict[str, JsonValue]:
    """The item as error metadata: the failure fields or the accept fields, never both."""
    drop: frozenset[str] = _SUCCESS_FIELDS if item.outcome == FAILED else _FAILURE_FIELDS
    dumped: dict[str, JsonValue] = item.model_dump(mode="json", exclude=set(drop))
    return dumped


def _incomplete(
    applied: bool, counts: AcceptCountsDto, items: list[AcceptItemDto]
) -> ReviewAcceptIncompleteError:
    verb: str = "accepted" if applied else "would be accepted"
    metadata: dict[str, JsonValue] = {
        "applied": applied,
        "counts": counts.model_dump(mode="json"),
        "items": [_metadata(item) for item in items],
    }
    return ReviewAcceptIncompleteError(
        f"{counts.failed} of {counts.requested} record(s) failed; {counts.accepted} {verb}.",
        metadata,
        next_steps=[
            "Fix the failed records and run the command again for them; the others are done."
            if applied
            else "Fix the failed records before you apply."
        ],
    )
