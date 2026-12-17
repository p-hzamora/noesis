"""Wires the `review auto-approve` handler over one Neo4j client per invocation.

A second entry point beside `KnowledgeHandlers` (precedent: `remember_handlers_builder`): the
handler needs Retrieval's related-record lookup, and building Retrieval for every review command
would be wasteful. Both builders share `build_knowledge_persistence`. Building the client opens
no connection, so `--help`, usage errors and a missing password never reach the store.
"""

from collections.abc import Awaitable, Callable

from noesis.bounded_context.knowledge.application.handlers.commands.auto_approve_knowledge_handler import (
    AutoApproveKnowledgeHandler,
)
from noesis.bounded_context.knowledge.application.services.record_reconciler import (
    RecordReconciler,
)
from noesis.bounded_context.knowledge.infrastructure.outbound.persistence import (
    KnowledgePersistence,
    build_knowledge_persistence,
)
from noesis.bounded_context.retrieval.infrastructure.inbound.knowledge import (
    RelatedRecordFinderAdapter,
)
from noesis.core import Environment
from noesis.shared_kernel.application.ports.clock import IClock
from noesis.shared_kernel.contracts.ports.knowledge import IRelatedRecordFinder
from noesis.shared_kernel.infrastructure.outbound.clock import SystemClockAdapter
from noesis.shared_kernel.infrastructure.outbound.neo4j import Neo4jClient

from .knowledge_handlers_builder import EXTRA_SCHEMA_STEPS
from .retrieval_handlers_builder import build_retrieval


def build_auto_approve(
    client: Neo4jClient,
    environment: Environment,
    *,
    finder: IRelatedRecordFinder | None = None,
) -> AutoApproveKnowledgeHandler:
    """Wire the handler over `client` (the caller closes it); opens no connection.

    Args:
        client: The invocation's Neo4j client.
        environment: Loaded settings.
        finder: Related-records lookup to use instead of Retrieval's (tests).
    """
    clock: IClock = SystemClockAdapter()
    persistence: KnowledgePersistence = build_knowledge_persistence(
        client, clock=clock, extra_steps=EXTRA_SCHEMA_STEPS
    )
    related: IRelatedRecordFinder = finder or RelatedRecordFinderAdapter(
        build_retrieval(client, environment).searcher
    )
    return AutoApproveKnowledgeHandler(
        uow_factory=persistence.uow_factory,
        clock=clock,
        ids=persistence.ids,
        schema=persistence.schema,
        queue_reader=persistence.auto_approval_read_repository,
        reconciler=RecordReconciler(finder=related, records=persistence.read_repository),
    )


async def with_auto_approve[T](
    environment: Environment, use: Callable[[AutoApproveKnowledgeHandler], Awaitable[T]]
) -> T:
    """Run `use` over the invocation's handler and close the client afterwards.

    Raises:
        InvalidConfigurationError: `NOESIS_NEO4J_PASSWORD` is not set.
    """
    async with Neo4jClient(environment.knowledge.neo4j_connection()) as client:
        return await use(build_auto_approve(client, environment))
