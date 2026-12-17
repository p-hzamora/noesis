"""Support for the `review auto-approve` tests: lazy loaders, builders, a finder and a read-port fake.

Every module of the feature (value objects, policy, reconciler, DTOs, mapper, handler) is imported
inside a function, never at module level, so this file imports and the tests that use it are
collected before the feature exists: each test then fails where it first touches the missing
behaviour, not at collection. The fakes duck-type the new ports for the same reason.

Scores in the application tests come from text overlap between a candidate and a stored record
(the finder only names ids), so the text constants below are tuned to land in one band each:
`BASE` against `RELATED` is related, `BASE` against `BASE` and `RELATED` against `RELATED` are
duplicates, the `CLEAN_*` texts overlap with nothing.
"""

import importlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Final

from tests.support.knowledge_commands import COMMIT
from tests.support.knowledge_support import AGENT, DEFAULT_SPACE_KEY, FakeKnowledgeStore
from tests.support.remember_support import FakeFinder
from tests.support.review_fakes import ReviewEnv, make_review_env

from noesis.bounded_context.knowledge.application.handlers.commands.capture_knowledge_handler import (
    CaptureKnowledgeCommand,
)
from noesis.bounded_context.knowledge.application.services.inputs import ProjectRef
from noesis.bounded_context.knowledge.domain.value_objects import (
    Applicability,
    AssertionPredicateEnum,
    Key,
    OwnershipEnum,
    RecordId,
    RecordStatusEnum,
    Slug,
    SourceKindEnum,
    SpaceId,
    Tag,
)
from noesis.exceptions import GraphStoreUnavailableError
from noesis.shared_kernel.contracts.retrieval import RecordSearchHitContract, RecordSearchHitItem

KNOWLEDGE: Final[str] = "noesis.bounded_context.knowledge"
ENUMS: Final[str] = f"{KNOWLEDGE}.domain.value_objects.enums"
SIMILAR_RECORD: Final[str] = f"{KNOWLEDGE}.domain.value_objects.similar_record"
CANDIDATE: Final[str] = f"{KNOWLEDGE}.domain.value_objects.auto_approval_candidate"
VERDICT: Final[str] = f"{KNOWLEDGE}.domain.value_objects.auto_approval_verdict"
ACTOR: Final[str] = f"{KNOWLEDGE}.domain.value_objects.actor"
POLICY: Final[str] = f"{KNOWLEDGE}.domain.services.auto_approval_policy"
RECONCILER: Final[str] = f"{KNOWLEDGE}.application.services.record_reconciler"
DTOS: Final[str] = f"{KNOWLEDGE}.application.dtos.auto_approve_dtos"
MAPPER: Final[str] = f"{KNOWLEDGE}.application.mappers.auto_approval_mapper"
HANDLER: Final[str] = f"{KNOWLEDGE}.application.handlers.commands.auto_approve_knowledge_handler"
REMEMBER: Final[str] = f"{KNOWLEDGE}.application.handlers.commands.remember_handler"

ACME_ID: Final[RecordId] = RecordId(value="0" * 25 + "7")
OTHER_ID: Final[RecordId] = RecordId(value="0" * 25 + "8")
INVOKER_TEXT: Final[str] = "auto-approve: clean (invoked by agent claude)"

BASE: Final[tuple[str, str]] = ("Retry policy for payments and refunds", "Use retries.")
RELATED: Final[tuple[str, str]] = ("Retry policy", "Use retries with exponential backoff.")
CLEAN_1: Final[tuple[str, str]] = (
    "Index rebuild schedule",
    "Rebuild nightly at two in the morning.",
)
CLEAN_2: Final[tuple[str, str]] = (
    "Websocket heartbeat interval",
    "Send a ping every thirty seconds.",
)
CLEAN_3: Final[tuple[str, str]] = (
    "Feature flag cleanup",
    "Delete flags after the rollout completes.",
)
CLEAN_4: Final[tuple[str, str]] = ("Cache warmup order", "Load hot keys before opening traffic.")
CLEAN_5: Final[tuple[str, str]] = (
    "Dependency pinning",
    "Pin every transitive dependency in the lockfile.",
)


def load(module: str, name: str) -> Any:
    """`module.name`, imported now; raises the real `ModuleNotFoundError`/`AttributeError` while the feature is missing."""
    return getattr(importlib.import_module(module), name)


# --- domain builders ---------------------------------------------------------------------------


def similar(record_id: str, score: float, band: str) -> Any:
    """A `SimilarRecord` in `band` (`duplicate` or `related`)."""
    return load(SIMILAR_RECORD, "SimilarRecord")(
        record_id=RecordId(value=record_id),
        score=score,
        band=load(ENUMS, "SimilarityBandEnum")(band),
    )


def candidate(**overrides: Any) -> Any:
    """An `AutoApprovalCandidate` that is clean by default: one project, `decision`, a commit source."""
    values: dict[str, Any] = {
        "record_id": RecordId(value="0" * 25 + "1"),
        "title": "Retry policy",
        "body": "Use retries.",
        "ownership": OwnershipEnum.GRAPH,
        "subtype": Slug(value="decision"),
        "applicability": Applicability(project_id=ACME_ID),
        "source_kinds": (SourceKindEnum.COMMIT,),
        "has_live_contradiction": False,
    }
    return load(CANDIDATE, "AutoApprovalCandidate")(**{**values, **overrides})


def judge(**overrides: Any) -> Any:
    """`AutoApprovalPolicy.judge` of a `candidate(**overrides)`."""
    return load(POLICY, "AutoApprovalPolicy").judge(candidate(**overrides))


# --- finder ------------------------------------------------------------------------------------

Hit = tuple[str, str, str]  # (record id, record type, authority)


class ScriptedFinder(FakeFinder):
    """A related-record finder with the answers a test scripts: hits, hit types, semantic state, failure.

    `hits` is a list of `(id, record_type, authority)` or a callable returning one, so a test can
    answer from the live fake store. `FakeFinder` hard-codes the record type and the semantic state.
    """

    def __init__(
        self,
        hits: Sequence[Hit] | Callable[[], Sequence[Hit]] = (),
        *,
        fail: bool = False,
        semantic_state: str = "absent",
    ) -> None:
        super().__init__(fail=fail)
        self._source: Sequence[Hit] | Callable[[], Sequence[Hit]] = hits
        self.semantic_state: str = semantic_state

    async def find(
        self, text: str, *, space_id: str, project_key: str | None, limit: int
    ) -> RecordSearchHitContract:
        self.calls += 1
        if self.fail:
            raise GraphStoreUnavailableError("index down", {})
        hits = self._source() if callable(self._source) else self._source
        return RecordSearchHitContract(
            hits=tuple(
                RecordSearchHitItem(
                    record_id=record_id,
                    record_type=record_type,
                    title="x",
                    authority=authority,
                    sources=("lexical",),
                    revised_at="2026-11-14T12:00:00Z",
                    rank=rank,
                )
                for rank, (record_id, record_type, authority) in enumerate(hits, start=1)
            ),
            pending_changes=0,
            semantic_state=self.semantic_state,
        )


def store_hits(
    store: FakeKnowledgeStore, *, record_type: str = "knowledge"
) -> Callable[[], list[Hit]]:
    """Answers with every knowledge record of the fake store, authority taken from its stored status.

    Like a real search that also returns the proposed record being judged: the mapper must drop it.
    """

    def hits() -> list[Hit]:
        return [
            (
                k.id.value,
                record_type,
                "authoritative" if k.status is RecordStatusEnum.ACCEPTED else "proposed",
            )
            for k in sorted(store.knowledge.values(), key=lambda k: k.id.value)
        ]

    return hits


# --- read port fake ----------------------------------------------------------------------------


class FakeAutoApprovalReadRepository:
    """`IAutoApprovalReadRepository` over the committed fake store (duck-typed: the ABC may not exist yet).

    Attributes:
        calls: `(project key, limit, cursor)` of every `list_proposed_facts` call.
        after_page: Awaited with each non-empty page right after it is read, so a test can change
            the store between the listing and the per-record unit of work.
    """

    def __init__(
        self,
        store: FakeKnowledgeStore,
        after_page: Callable[[Any], Any] | None = None,
    ) -> None:
        self._store: FakeKnowledgeStore = store
        self.after_page: Callable[[Any], Any] | None = after_page
        self.calls: list[tuple[str | None, int, str | None]] = []

    def _facts(self, record_id: str) -> Any:
        knowledge = self._store.knowledge[record_id]
        content = knowledge.head.content
        project_id = knowledge.applicability.project_id
        contradicts = any(
            a.predicate is AssertionPredicateEnum.CONTRADICTS
            and a.status in (RecordStatusEnum.PROPOSED, RecordStatusEnum.ACCEPTED)
            and record_id in (a.subject_id.value, a.object_id.value)
            for a in self._store.assertions.values()
        )
        return load(DTOS, "AutoApprovalFactsDto")(
            id=record_id,
            title=content.title,
            body=getattr(content, "body", None),
            ownership=knowledge.ownership.value,
            subtype=knowledge.subtype.value,
            head_revision=knowledge.head_number,
            project_id=project_id.value if project_id else None,
            project_key=self._store.projects[project_id.value].key.value if project_id else None,
            tags=tuple(t.value for t in knowledge.applicability.sorted_tags),
            source_kinds=tuple(
                self._store.sources[s.value].kind.value for s in knowledge.head.source_ids
            ),
            has_live_contradiction=contradicts,
        )

    async def list_proposed_facts(
        self, space_id: SpaceId, *, project: Key | None, limit: int, cursor: str | None
    ) -> Any:
        """Proposed knowledge of the space, ascending id after `cursor`; `project` plus space-wide."""
        self.calls.append((project.value if project else None, limit, cursor))
        eligible: list[Any] = []
        for record in sorted(self._store.knowledge.values(), key=lambda k: k.id.value):
            if record.space_id != space_id or record.status is not RecordStatusEnum.PROPOSED:
                continue
            if cursor and record.id.value <= cursor:
                continue
            facts = self._facts(record.id.value)
            if project and facts.project_key not in (None, project.value):
                continue
            eligible.append(facts)
        page = eligible[:limit]
        if page and self.after_page is not None:
            await self.after_page(page)
        return load(DTOS, "AutoApprovalFactsPageDto")(
            items=tuple(page),
            next_cursor=page[-1].id if len(eligible) > limit else None,
        )


# --- the unit-test world -----------------------------------------------------------------------


@dataclass(slots=True)
class AutoApproveWorld:
    """A fake store, a finder over it, a read port and the handler/reconciler factories."""

    env: ReviewEnv
    finder: ScriptedFinder
    read: FakeAutoApprovalReadRepository

    def reconciler(self, **overrides: Any) -> Any:
        """A `RecordReconciler` over this world's finder and record reader."""
        return load(RECONCILER, "RecordReconciler")(
            finder=overrides.pop("finder", self.finder), records=self.env.records, **overrides
        )

    def handler(
        self,
        uow_factory: Any = None,
        *,
        reader: Any = None,
        reconciler: Any = None,
        schema: Any = None,
    ) -> Any:
        """The `AutoApproveKnowledgeHandler` over the fakes."""
        return load(HANDLER, "AutoApproveKnowledgeHandler")(
            uow_factory=uow_factory or self.env.uow,
            clock=self.env.clock,
            ids=self.env.ids,
            schema=schema or self.env.schema,
            queue_reader=reader or self.read,
            reconciler=reconciler or self.reconciler(),
        )

    async def seed(
        self,
        key: str,
        text: tuple[str, str],
        *,
        project: str | None = "acme",
        tags: tuple[str, ...] = (),
        subtype: str = "decision",
        status: RecordStatusEnum = RecordStatusEnum.PROPOSED,
    ) -> RecordId:
        """Capture graph-owned knowledge with `text` as (title, body), then force its stored status."""
        result = await self.env.base.capture_knowledge.handle(
            CaptureKnowledgeCommand(
                idempotency_key=key,
                space_key=DEFAULT_SPACE_KEY,
                title=text[0],
                body=text[1],
                subtype=Slug(value=subtype),
                actor=AGENT,
                project=ProjectRef(key=Key(value=project)) if project else None,
                tags=tuple(Tag(value=t) for t in tags),
                sources=(COMMIT,),
            )
        )
        record_id = RecordId(value=result.record_id)
        record = self.env.store.knowledge[record_id.value]
        record.status = status
        return record_id

    async def mixed(self) -> MixedSet:
        """An accepted `base` and six proposed records: clean, duplicate, related, space-wide, odd subtype, migrated."""
        base = await self.seed("base", BASE, status=RecordStatusEnum.ACCEPTED)
        return MixedSet(
            base=base,
            clean=await self.seed("clean", CLEAN_1),
            duplicate=await self.seed("dup", BASE),
            related=await self.seed("rel", RELATED),
            space_wide=await self.seed("space", CLEAN_2, project=None),
            odd_subtype=await self.seed("sub", CLEAN_3, subtype="preference"),
            migrated=await self.seed("mig", CLEAN_4, tags=("origin:migrated",)),
        )


@dataclass(frozen=True, slots=True)
class MixedSet:
    """Ids of `AutoApproveWorld.mixed`; ids ascend in field order."""

    base: RecordId
    clean: RecordId
    duplicate: RecordId
    related: RecordId
    space_wide: RecordId
    odd_subtype: RecordId
    migrated: RecordId


async def make_world(*, steps: tuple[str, ...] | None = None) -> AutoApproveWorld:
    """A fresh review environment whose finder answers from the store it belongs to."""
    env = await make_review_env() if steps is None else await make_review_env(steps=steps)
    finder = ScriptedFinder(store_hits(env.store))
    return AutoApproveWorld(env=env, finder=finder, read=FakeAutoApprovalReadRepository(env.store))


def command(**overrides: Any) -> Any:
    """An `AutoApproveKnowledgeCommand` for the default space, invoked by the `claude` agent (preview unless `apply=True`)."""
    values: dict[str, Any] = {"space_key": DEFAULT_SPACE_KEY, "invoker": AGENT}
    return load(HANDLER, "AutoApproveKnowledgeCommand")(**{**values, **overrides})


def by_id(result: Any) -> dict[str, Any]:
    """The items of a result keyed by record id."""
    return {item.id: item for item in result.items}


def triples(result: Any) -> list[tuple[str, str, tuple[str, ...]]]:
    """`(id, verdict, reasons)` of every item, in order, as plain strings."""
    return [(i.id, str(i.verdict), tuple(str(r) for r in i.reasons)) for i in result.items]
