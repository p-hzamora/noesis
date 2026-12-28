"""What the review command handlers share: the common prelude, ledger replay and space lookup."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from noesis.bounded_context.knowledge.application.dtos import ReviewStateDto
from noesis.bounded_context.knowledge.application.handlers.types import (
    KnowledgeUnitOfWorkFactory,
)
from noesis.bounded_context.knowledge.application.ports.ids import IRecordIdGenerator
from noesis.bounded_context.knowledge.application.ports.ledger import LedgerEntry
from noesis.bounded_context.knowledge.application.ports.read_repositories import (
    IRecordReadRepository,
)
from noesis.bounded_context.knowledge.application.ports.schema import IStoreSchema
from noesis.bounded_context.knowledge.application.ports.uow import IKnowledgeUnitOfWork
from noesis.bounded_context.knowledge.application.services.idempotency import (
    fingerprint_request,
    read_ledger,
    replay_of,
)
from noesis.bounded_context.knowledge.application.services.record_reference_resolver import (
    RecordReferenceResolver,
)
from noesis.bounded_context.knowledge.application.services.schema_steps import (
    CORE_STEP,
    REVIEW_STEP,
    require_steps,
)
from noesis.bounded_context.knowledge.domain.value_objects import (
    Actor,
    Key,
    RecordId,
    ReviewableRecordTypeEnum,
    SpaceId,
)
from noesis.exceptions import (
    EntryAlreadyExistsError,
    InvalidRecordError,
    RecordNotFoundError,
    RecordNotReviewableError,
    SpaceNotFoundError,
)
from noesis.shared_kernel.application.dtos import BaseDto
from noesis.shared_kernel.application.ports.clock import IClock
from noesis.shared_kernel.domain import JsonValue
from noesis.utils import FrozenObject

RERUN_HINT: str = "Rerun the same command; records already accepted are skipped."


class ReviewMutationCommand(FrozenObject):
    """The fields every mutating review command has.

    Attributes:
        space_key: Key of the active space.
        actor: Who acts.
        apply: False for a preview: every check runs, nothing is written.
        idempotency_key: Caller-chosen key; required to apply, unless the handler derives one.
    """

    space_key: Key
    actor: Actor
    apply: bool = True
    idempotency_key: str | None = None


@dataclass(frozen=True, slots=True)
class Prelude:
    """What a handler knows before it opens its writing unit of work.

    Attributes:
        space_id: The command's space.
        fingerprint: Request fingerprint; empty for a preview.
        replay: The ledger entry to replay, or None.
        key: The ledger key to use (given or derived); empty for a preview.
    """

    space_id: SpaceId
    fingerprint: str
    replay: LedgerEntry | None
    key: str = ""


async def require_space_id(records: IRecordReadRepository, key: Key) -> SpaceId:
    """Id of the space with `key`, for the query handlers.

    Raises:
        SpaceNotFoundError: No such space.
    """
    space_id: SpaceId | None = await records.get_space_id(key)
    if space_id is None:
        raise SpaceNotFoundError(
            f"No knowledge space has the key {key.value!r}.",
            {"space_key": key.value},
            next_steps=["Run `noesis store init` or check the configured space key."],
        )
    return space_id


def reviewable_state(states: Sequence[ReviewStateDto], record_id: RecordId) -> ReviewStateDto:
    """The review state of `record_id` among `states`.

    Raises:
        RecordNotFoundError: Unknown id, or a record of another space.
        RecordNotReviewableError: The record's type has no status.
    """
    state: ReviewStateDto | None = next((s for s in states if s.record_id == record_id.value), None)
    if state is None:
        raise RecordNotFoundError(
            f"No record {record_id.value} in this space.",
            {"record_id": record_id.value},
            next_steps=["Check the id and the active space."],
        )
    if state.record_type not in ReviewableRecordTypeEnum:
        raise RecordNotReviewableError(
            f"A {state.record_type} has no review status.",
            {"record_id": record_id.value, "record_type": state.record_type},
        )
    return state


def result_extra(result: BaseDto) -> dict[str, JsonValue]:
    """The ledger `extra` that lets a replay rebuild `result`."""
    dumped: Any = result.model_dump(mode="json", exclude={"replayed"})
    return {"result": dumped}


def result_from[TDto: BaseDto](entry: LedgerEntry, dto_type: type[TDto]) -> TDto:
    """Rebuild a stored result and mark it replayed."""
    return dto_type.model_validate({**entry.extra["result"], "replayed": True})  # type: ignore[dict-item]


class ReviewSupport:
    """Dependencies and steps common to every review command handler."""

    def __init__(
        self,
        *,
        uow_factory: KnowledgeUnitOfWorkFactory,
        clock: IClock,
        ids: IRecordIdGenerator,
        schema: IStoreSchema,
    ) -> None:
        self.uow_factory: KnowledgeUnitOfWorkFactory = uow_factory
        self.clock: IClock = clock
        self.schema: IStoreSchema = schema
        self.references: RecordReferenceResolver = RecordReferenceResolver(
            uow_factory=uow_factory, clock=clock, ids=ids
        )

    async def require_schema(self) -> None:
        """Fail unless the `core` and `review` steps are applied."""
        await require_steps(self.schema, CORE_STEP, REVIEW_STEP)

    async def prelude(
        self, command: ReviewMutationCommand, ledger_command: str, *, derive_key: bool = False
    ) -> Prelude:
        """Schema, space, then (when applying) the key and the ledger replay.

        Args:
            command: The command.
            ledger_command: The ledger command name.
            derive_key: Build `<ledger command>:<fingerprint hex>` when the command has no key,
                so a retry of the same request replays. Otherwise a missing key is an error.

        Raises:
            StoreNotInitialisedError: A required step is missing.
            SpaceNotFoundError: The space key is unknown.
            InvalidRecordError: Applying without an idempotency key.
            IdempotencyKeyReusedError: The key served a different request.
        """
        await self.require_schema()
        space_id: SpaceId = await self.references.resolve_space(command.space_key)
        if not command.apply:
            return Prelude(space_id=space_id, fingerprint="", replay=None)
        fingerprint: str = fingerprint_request(ledger_command, command, exclude={"idempotency_key"})
        key: str | None = command.idempotency_key
        if key is None and derive_key:
            key = f"{ledger_command}:{fingerprint.removeprefix('sha256:')}"
        if not key:
            raise InvalidRecordError(
                "Applying this command needs an idempotency key.",
                next_steps=["Pass --idempotency-key."],
            )
        replay: LedgerEntry | None = replay_of(
            await read_ledger(self.uow_factory, space_id, key),
            command=ledger_command,
            fingerprint=fingerprint,
        )
        return Prelude(space_id=space_id, fingerprint=fingerprint, replay=replay, key=key)

    async def raced(
        self,
        uow: IKnowledgeUnitOfWork,
        command: ReviewMutationCommand,
        ledger_command: str,
        prelude: Prelude,
    ) -> LedgerEntry | None:
        """An identical request that committed while this one waited for the record lock."""
        if not command.apply or not prelude.key:
            return None
        return replay_of(
            await uow.ledger.get(prelude.space_id, prelude.key),
            command=ledger_command,
            fingerprint=prelude.fingerprint,
        )

    async def winner(
        self,
        error: EntryAlreadyExistsError,
        command: ReviewMutationCommand,
        ledger_command: str,
        prelude: Prelude,
    ) -> LedgerEntry:
        """The entry an identical concurrent request wrote; re-raises `error` when none."""
        found: LedgerEntry | None = replay_of(
            await read_ledger(self.uow_factory, prelude.space_id, prelude.key),
            command=ledger_command,
            fingerprint=prelude.fingerprint,
        )
        if found is None:
            raise error
        return found
