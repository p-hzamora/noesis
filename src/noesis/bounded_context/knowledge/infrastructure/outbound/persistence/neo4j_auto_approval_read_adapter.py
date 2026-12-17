"""`IAutoApprovalReadRepository`: proposed Knowledge with the facts auto-approval judges."""

from typing import Any, LiteralString

from noesis.bounded_context.knowledge.application.dtos import AutoApprovalFactsPageDto
from noesis.bounded_context.knowledge.application.ports.read_repositories import (
    IAutoApprovalReadRepository,
)
from noesis.bounded_context.knowledge.domain.value_objects import Key, SpaceId
from noesis.shared_kernel.infrastructure.outbound.neo4j import Neo4jClient

from .mappers.auto_approval_facts_mapper import AutoApprovalFactsMapper

# Proposed Knowledge, ascending id. `$project_key` selects that project plus space-wide records.
# A live contradiction is a proposed or accepted `contradicts` assertion with the record as
# subject or object.
_PROPOSED_FACTS: LiteralString = """
MATCH (knowledge:Knowledge {space_id: $space_id, status: 'proposed'})
WHERE ($cursor IS NULL OR knowledge.id > $cursor)
OPTIONAL MATCH (knowledge)-[:BELONGS_TO_PROJECT]->(project:Project)
WITH knowledge, project
WHERE $project_key IS NULL OR project IS NULL OR project.key = $project_key
ORDER BY knowledge.id
LIMIT $fetch
MATCH (head:Revision {revision_key: knowledge.id + ':' + toString(knowledge.head_revision)})
OPTIONAL MATCH (source:Source {space_id: $space_id})
WHERE source.id IN head.source_ids
WITH knowledge, project, head, collect(source.kind) AS source_kinds
OPTIONAL MATCH (assertion:Assertion {space_id: $space_id, predicate: 'contradicts'})
WHERE assertion.status IN ['proposed', 'accepted']
  AND (assertion.subject_id = knowledge.id OR assertion.object_id = knowledge.id)
WITH knowledge, project, head, source_kinds, count(assertion) AS contradictions
RETURN properties(knowledge) AS node, properties(head) AS head, project.key AS project_key,
       source_kinds, contradictions
ORDER BY knowledge.id
"""


class Neo4jAutoApprovalReadAdapter(IAutoApprovalReadRepository):
    """Each call reads in its own short transaction."""

    def __init__(self, client: Neo4jClient) -> None:
        self._client: Neo4jClient = client

    async def list_proposed_facts(
        self, space_id: SpaceId, *, project: Key | None, limit: int, cursor: str | None
    ) -> AutoApprovalFactsPageDto:
        """Proposed Knowledge, ascending id after `cursor`; fetches one extra row to know if more remain."""
        async with await self._client.begin() as transaction:
            rows: list[dict[str, Any]] = await transaction.run(
                _PROPOSED_FACTS,
                {
                    "space_id": space_id.value,
                    "project_key": project.value if project else None,
                    "cursor": cursor,
                    "fetch": limit + 1,
                },
            )
        page: list[dict[str, Any]] = rows[:limit]
        return AutoApprovalFactsPageDto(
            items=tuple(AutoApprovalFactsMapper.to_dto(row) for row in page),
            next_cursor=page[-1]["node"]["id"] if len(rows) > limit else None,
        )
