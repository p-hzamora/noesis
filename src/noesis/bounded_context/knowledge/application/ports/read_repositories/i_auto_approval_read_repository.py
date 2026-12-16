"""Read side of auto-approval: the proposed Knowledge and the facts its policy judges."""

import abc

from noesis.bounded_context.knowledge.application.dtos import AutoApprovalFactsPageDto
from noesis.bounded_context.knowledge.domain.value_objects import Key, SpaceId


class IAutoApprovalReadRepository(abc.ABC):
    """Proposed Knowledge with the facts auto-approval needs, as DTOs."""

    @abc.abstractmethod
    async def list_proposed_facts(
        self, space_id: SpaceId, *, project: Key | None, limit: int, cursor: str | None
    ) -> AutoApprovalFactsPageDto:
        """Proposed Knowledge only, ascending id after `cursor`.

        `project` lists that project plus space-wide records (the policy skips the space-wide
        ones). `next_cursor` is the last returned id when more remain.
        """
        ...
