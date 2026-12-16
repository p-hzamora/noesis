"""Auto-approve: promote clean proposed Knowledge to accepted, as the `auto-approve` agent.

Only records that pass the domain policy are accepted; duplicates, conflicts and anything the
policy doubts are left for a person. A record that would revise an authoritative one is only
reported. One unit of work per accepted record, pinned to the head revision that was judged.
"""

from pydantic import Field

from noesis.bounded_context.knowledge.application.dtos import (
    AutoApprovalFactsDto,
    AutoApprovalFactsPageDto,
    AutoApproveCountsDto,
    AutoApproveItemDto,
    AutoApproveResultDto,
    PendingRecordChange,
)
from noesis.bounded_context.knowledge.application.handlers.types import (
    KnowledgeUnitOfWorkFactory,
)
from noesis.bounded_context.knowledge.application.mappers import (
    to_candidate,
    to_item_dto,
    to_similar_records,
)
from noesis.bounded_context.knowledge.application.ports.ids import IRecordIdGenerator
from noesis.bounded_context.knowledge.application.ports.ledger import LedgerEntry
from noesis.bounded_context.knowledge.application.ports.read_repositories import (
    IAutoApprovalReadRepository,
)
from noesis.bounded_context.knowledge.application.ports.schema import IStoreSchema
from noesis.bounded_context.knowledge.application.services.idempotency import (
    fingerprint_request,
    read_ledger,
    replay_of,
)
from noesis.bounded_context.knowledge.application.services.record_changes import (
    pending_changes_from,
)
from noesis.bounded_context.knowledge.application.services.record_reconciler import (
    AcceptedInRun,
    ReconciliationOutcome,
    RecordReconciler,
)
from noesis.bounded_context.knowledge.application.services.review_support import (
    RERUN_HINT,
    ReviewSupport,
)
from noesis.bounded_context.knowledge.domain.entities import Knowledge, ReviewDecision
from noesis.bounded_context.knowledge.domain.services import (
    AutoApprovalPolicy,
    ReviewAuthorityPolicy,
)
from noesis.bounded_context.knowledge.domain.value_objects import (
    AUTO_APPROVAL_ACTOR,
    Actor,
    AutoApprovalCandidate,
    AutoApprovalReasonEnum,
    AutoApprovalVerdict,
    AutoApprovalVerdictEnum,
    DecisionBasisEnum,
    Key,
    RecordId,
    RecordStatusEnum,
    SpaceId,
)
from noesis.exceptions import (
    AppException,
    EntryAlreadyExistsError,
    IdempotencyKeyReusedError,
    InvalidStatusTransitionError,
    ReviewNotAuthorisedError,
    RevisionConflictError,
    StatusConflictError,
)
from noesis.shared_kernel.application.handlers import IHandler
from noesis.shared_kernel.application.ports.clock import IClock
from noesis.utils import FrozenObject

AUTO_APPROVE_COMMAND: str = "review.auto-approve"
KEY_PREFIX: str = "auto-approve:"
KNOWLEDGE_TYPE: str = "knowledge"
REVISE_NEXT_STEPS: tuple[str, ...] = (
    "Merge records that cover the same topic with `noesis consolidation propose`.",
    "Or replace the older one with `noesis assertion propose --predicate supersedes`.",
)


class AutoApproveKnowledgeCommand(FrozenObject):
    """Judge the proposed Knowledge and, when `apply`, accept the clean records.

    Attributes:
        space_key: Key of the active space.
        invoker: Who runs it; named in the decision reason only (the decider is `auto-approve`).
        project: Only that project's records and space-wide ones (which are skipped); None for all.
        limit: Most records judged in one run.
        cursor: Last id of the previous run; the next run starts after it.
        apply: False for a preview.
    """

    space_key: Key
    invoker: Actor
    project: Key | None = None
    limit: int = Field(default=50, ge=1)
    cursor: str | None = None
    apply: bool = False


class _AcceptedRequest(FrozenObject):
    """What an accept is keyed and fingerprinted by."""

    record_id: str
    head_revision: int


class AutoApproveKnowledgeHandler(IHandler[AutoApproveKnowledgeCommand, AutoApproveResultDto]):
    """Reads one page of proposed Knowledge, judges each record and accepts the clean ones."""

    def __init__(
        self,
        *,
        uow_factory: KnowledgeUnitOfWorkFactory,
        clock: IClock,
        ids: IRecordIdGenerator,
        schema: IStoreSchema,
        queue_reader: IAutoApprovalReadRepository,
        reconciler: RecordReconciler,
    ) -> None:
        self._support: ReviewSupport = ReviewSupport(
            uow_factory=uow_factory, clock=clock, ids=ids, schema=schema
        )
        self._queue_reader: IAutoApprovalReadRepository = queue_reader
        self._reconciler: RecordReconciler = reconciler

    async def handle(self, action: AutoApproveKnowledgeCommand) -> AutoApproveResultDto:
        """Preview or apply auto-approval for one page of proposed Knowledge.

        Raises:
            StoreNotInitialisedError: A required schema step is not applied.
            SpaceNotFoundError: The space key is unknown.
            AppException: Any error that stops a run mid-way, with `accepted_before_failure`
                and `last_accepted_id` in its metadata and a rerun hint in its next steps.
        """
        await self._support.require_schema()
        space_id: SpaceId = await self._support.references.resolve_space(action.space_key)
        page: AutoApprovalFactsPageDto = await self._queue_reader.list_proposed_facts(
            space_id, project=action.project, limit=action.limit, cursor=action.cursor
        )
        items: list[AutoApproveItemDto] = []
        written: list[str] = []
        in_run: list[AcceptedInRun] = []
        try:
            for facts in page.items:
                stale: AutoApproveItemDto | None = await self._stale(space_id, facts)
                if stale is not None:
                    items.append(stale)
                    continue
                outcome: ReconciliationOutcome = await self._reconciler.reconcile(
                    title=facts.title,
                    body=facts.body or "",
                    record_type=KNOWLEDGE_TYPE,
                    space_id=space_id,
                    project_key=facts.project_key,
                    also_authoritative=tuple(in_run),
                )
                candidate: AutoApprovalCandidate = to_candidate(
                    facts, to_similar_records(outcome.reconciliation), outcome.lookup_available
                )
                verdict: AutoApprovalVerdict = AutoApprovalPolicy.judge(candidate)
                if verdict.verdict is not AutoApprovalVerdictEnum.ACCEPT:
                    items.append(to_item_dto(facts, verdict, decision_seq=None))
                    continue
                in_run.append(
                    AcceptedInRun(
                        record_id=candidate.record_id,
                        text=f"{facts.title} {facts.body or ''}".strip(),
                    )
                )
                if not action.apply:
                    items.append(to_item_dto(facts, verdict, decision_seq=None))
                    continue
                item: AutoApproveItemDto = await self._accept(action, space_id, facts, verdict)
                if item.verdict == AutoApprovalVerdictEnum.ACCEPT.value and not item.replayed:
                    written.append(item.id)
                items.append(item)
        except AppException as error:
            error.metadata["accepted_before_failure"] = len(written)
            error.metadata["last_accepted_id"] = written[-1] if written else None
            error.next_steps = (*error.next_steps, RERUN_HINT)
            raise
        return self._result(action, space_id, page, items)

    async def _stale(
        self, space_id: SpaceId, facts: AutoApprovalFactsDto
    ) -> AutoApproveItemDto | None:
        """A record no longer proposed at its listed revision, before it is reconciled.

        Reported as our own replayed accept when the ledger shows it, else a revision conflict.
        """
        async with self._support.uow_factory() as uow:
            knowledge: Knowledge | None = await uow.knowledge.get(
                RecordId(value=facts.id), space_id=space_id
            )
        if (
            knowledge is not None
            and knowledge.status is RecordStatusEnum.PROPOSED
            and knowledge.head_number == facts.head_revision
        ):
            return None
        key: str = f"{KEY_PREFIX}{facts.id}:{facts.head_revision}"
        fingerprint: str = fingerprint_request(
            AUTO_APPROVE_COMMAND,
            _AcceptedRequest(record_id=facts.id, head_revision=facts.head_revision),
        )
        return await self._replayed(
            space_id, facts, AutoApprovalVerdict.accepted(), key, fingerprint
        )

    async def _accept(
        self,
        action: AutoApproveKnowledgeCommand,
        space_id: SpaceId,
        facts: AutoApprovalFactsDto,
        verdict: AutoApprovalVerdict,
    ) -> AutoApproveItemDto:
        """Accept one record in its own unit of work; a record that changed is skipped."""
        support: ReviewSupport = self._support
        request: _AcceptedRequest = _AcceptedRequest(
            record_id=facts.id, head_revision=facts.head_revision
        )
        key: str = f"{KEY_PREFIX}{facts.id}:{facts.head_revision}"
        fingerprint: str = fingerprint_request(AUTO_APPROVE_COMMAND, request)
        try:
            async with support.uow_factory() as uow:
                knowledge: Knowledge | None = await uow.knowledge.get_for_update(
                    RecordId(value=facts.id), space_id=space_id
                )
                if (
                    knowledge is None
                    or knowledge.status is not RecordStatusEnum.PROPOSED
                    or knowledge.head_number != facts.head_revision
                ):
                    return _skipped(facts, AutoApprovalReasonEnum.REVISION_CONFLICT)
                try:
                    ReviewAuthorityPolicy.check(AUTO_APPROVAL_ACTOR, [knowledge.applicability])
                except ReviewNotAuthorisedError:
                    return _skipped(facts, AutoApprovalReasonEnum.SCOPE_REQUIRES_USER)
                decision: ReviewDecision = knowledge.accept(
                    expected_revision=facts.head_revision,
                    actor=AUTO_APPROVAL_ACTOR,
                    reason=(
                        "auto-approve: clean "
                        f"(invoked by {action.invoker.kind.value} {action.invoker.name})"
                    ),
                    basis=DecisionBasisEnum.AUTO_APPROVAL,
                    now=support.clock.now(),
                )
                changes: list[PendingRecordChange] = pending_changes_from(
                    knowledge.collect_events(),
                    record_type="knowledge",
                    status=knowledge.status.value,
                    occurred_at=decision.decided_at,
                    head_revision=knowledge.head_number,
                )
                await uow.knowledge.save(knowledge)
                await uow.ledger.record(
                    LedgerEntry(
                        space_id=space_id,
                        key=key,
                        command=AUTO_APPROVE_COMMAND,
                        fingerprint=fingerprint,
                        record_id=knowledge.id,
                        revision=decision.pinned_revision,
                        extra={"decision_seq": decision.seq},
                        recorded_at=decision.decided_at,
                    )
                )
                for change in changes:
                    await uow.changes.append(change)
                await uow.commit()
        except RevisionConflictError, StatusConflictError, InvalidStatusTransitionError:
            return _skipped(facts, AutoApprovalReasonEnum.REVISION_CONFLICT)
        except EntryAlreadyExistsError:
            return await self._replayed(space_id, facts, verdict, key, fingerprint)
        return to_item_dto(facts, verdict, decision_seq=decision.seq)

    async def _replayed(
        self,
        space_id: SpaceId,
        facts: AutoApprovalFactsDto,
        verdict: AutoApprovalVerdict,
        key: str,
        fingerprint: str,
    ) -> AutoApproveItemDto:
        """An identical concurrent run accepted it first: report that, else a revision conflict."""
        try:
            winner: LedgerEntry | None = replay_of(
                await read_ledger(self._support.uow_factory, space_id, key),
                command=AUTO_APPROVE_COMMAND,
                fingerprint=fingerprint,
            )
        except IdempotencyKeyReusedError:
            winner = None
        if winner is None:
            return _skipped(facts, AutoApprovalReasonEnum.REVISION_CONFLICT)
        seq: object = winner.extra.get("decision_seq")
        return to_item_dto(
            facts, verdict, decision_seq=seq if isinstance(seq, int) else None, replayed=True
        )

    @staticmethod
    def _result(
        action: AutoApproveKnowledgeCommand,
        space_id: SpaceId,
        page: AutoApprovalFactsPageDto,
        items: list[AutoApproveItemDto],
    ) -> AutoApproveResultDto:
        def count(verdict: AutoApprovalVerdictEnum) -> int:
            return sum(1 for item in items if item.verdict == verdict.value)

        revise: int = count(AutoApprovalVerdictEnum.REVISE)
        return AutoApproveResultDto(
            applied=action.apply,
            counts=AutoApproveCountsDto(
                evaluated=len(items),
                accepted=count(AutoApprovalVerdictEnum.ACCEPT),
                skipped=count(AutoApprovalVerdictEnum.SKIP),
                revise=revise,
            ),
            items=tuple(items),
            next_cursor=page.next_cursor,
            space_id=space_id.value,
            next_steps=REVISE_NEXT_STEPS if revise else (),
        )


def _skipped(facts: AutoApprovalFactsDto, reason: AutoApprovalReasonEnum) -> AutoApproveItemDto:
    """A record that was clean when judged but could not be accepted at its turn."""
    return to_item_dto(facts, AutoApprovalVerdict.skipped(reason), decision_seq=None)
