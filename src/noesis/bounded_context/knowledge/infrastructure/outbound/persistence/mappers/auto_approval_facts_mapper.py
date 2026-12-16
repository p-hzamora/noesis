"""Query row -> `AutoApprovalFactsDto`."""

from typing import Any

from noesis.bounded_context.knowledge.application.dtos import AutoApprovalFactsDto


class AutoApprovalFactsMapper:
    """Maps one row of the proposed-facts query to its DTO."""

    @staticmethod
    def to_dto(row: dict[str, Any]) -> AutoApprovalFactsDto:
        """The facts of one proposed Knowledge.

        Args:
            row: `node` and `head` (node properties), `project_key`, `source_kinds` and
                `contradictions` (count of live `contradicts` assertions involving the record).
        """
        node: dict[str, Any] = row["node"]
        head: dict[str, Any] = row["head"]
        return AutoApprovalFactsDto(
            id=node["id"],
            title=head["title"],
            body=head.get("body"),
            ownership=node["ownership"],
            subtype=node["subtype"],
            head_revision=node["head_revision"],
            project_id=node.get("project_id"),
            project_key=row["project_key"],
            tags=tuple(node.get("tags", [])),
            source_kinds=tuple(row["source_kinds"]),
            has_live_contradiction=row["contradictions"] > 0,
        )
