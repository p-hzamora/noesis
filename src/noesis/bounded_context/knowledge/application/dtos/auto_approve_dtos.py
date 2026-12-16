"""What the auto-approve read side returns and what the auto-approve command reports."""

from noesis.shared_kernel.application.dtos import BaseDto


class AutoApprovalFactsDto(BaseDto):
    """The facts of one proposed Knowledge record that auto-approval judges.

    Attributes:
        id: The record id.
        title: Head-revision title.
        body: Head-revision text; None when a file owns the text.
        ownership: `file` or `graph`.
        subtype: The record's subtype.
        head_revision: The head revision number the facts were read at.
        project_id: The record's project id; None when space-wide.
        project_key: That project's key; None when space-wide.
        tags: The record's tags.
        source_kinds: Kind of each source the head revision cites.
        has_live_contradiction: A proposed or accepted `contradicts` assertion involves it.
    """

    id: str
    title: str
    body: str | None
    ownership: str
    subtype: str
    head_revision: int
    project_id: str | None
    project_key: str | None
    tags: tuple[str, ...]
    source_kinds: tuple[str, ...]
    has_live_contradiction: bool


class AutoApprovalFactsPageDto(BaseDto):
    """One page of proposed Knowledge facts.

    Attributes:
        items: The facts, ascending id.
        next_cursor: Last returned id when more remain; None on the last page.
    """

    items: tuple[AutoApprovalFactsDto, ...]
    next_cursor: str | None


class AutoApproveItemDto(BaseDto):
    """The verdict for one proposed record.

    Attributes:
        id: The record id.
        title: Its title.
        head_revision: The head revision judged.
        verdict: `accept`, `skip` or `revise`.
        reasons: Why; the first is the primary reason.
        existing_id: The matching authoritative record, when any.
        score: Its similarity.
        decision_seq: Sequence of the decision written; None unless accepted and applied.
        replayed: An identical concurrent run already accepted it.
    """

    id: str
    title: str
    head_revision: int
    verdict: str
    reasons: tuple[str, ...]
    existing_id: str | None = None
    score: float | None = None
    decision_seq: int | None = None
    replayed: bool = False


class AutoApproveCountsDto(BaseDto):
    """Tallies of a run.

    Attributes:
        evaluated: Records judged.
        accepted: Items with verdict accept (would-accept in a preview; `applied` says which).
        skipped: Items with verdict skip.
        revise: Items with verdict revise.
    """

    evaluated: int
    accepted: int
    skipped: int
    revise: int


class AutoApproveResultDto(BaseDto):
    """The outcome of one auto-approve run.

    Attributes:
        applied: False for a preview, True when accepts were written.
        counts: Tallies.
        items: One entry per record judged, ascending id.
        next_cursor: Pass as `--cursor` to continue; None when the queue is exhausted.
        space_id: The space.
        next_steps: What to do about `revise` items.
    """

    applied: bool
    counts: AutoApproveCountsDto
    items: tuple[AutoApproveItemDto, ...]
    next_cursor: str | None
    space_id: str
    next_steps: tuple[str, ...] = ()
