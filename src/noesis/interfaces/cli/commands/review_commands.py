"""`noesis review`: the queue, accept, auto-approve, retract, the decision log and repair.

Check order (20-review.md): usage errors (exit 2, no I/O); user presence, then the bulk
accept's actor check (the handler, before any store access); store access; the rest is the
handlers'. Without `--yes` a command runs every check and writes nothing.
"""

import asyncio
import re
from typing import Annotated

import typer

from noesis.bounded_context.knowledge.application.dtos import (
    AcceptManyResultDto,
    AutoApproveResultDto,
    BulkAcceptResultDto,
    RepairResultDto,
    RetractResultDto,
    ReviewDecisionDto,
    ReviewQueuePageDto,
    ReviewStateDto,
)
from noesis.bounded_context.knowledge.application.handlers.commands.accept_records_handler import (
    AcceptRecordsCommand,
    AcceptTarget,
)
from noesis.bounded_context.knowledge.application.handlers.commands.auto_approve_knowledge_handler import (
    AutoApproveKnowledgeCommand,
)
from noesis.bounded_context.knowledge.application.handlers.commands.bulk_accept_knowledge_by_tag_handler import (
    BulkAcceptKnowledgeByTagCommand,
)
from noesis.bounded_context.knowledge.application.handlers.commands.repair_supersession_effects_handler import (
    RepairSupersessionEffectsCommand,
)
from noesis.bounded_context.knowledge.application.handlers.commands.retract_assertion_handler import (
    RetractAssertionCommand,
)
from noesis.bounded_context.knowledge.application.handlers.commands.retract_knowledge_handler import (
    RetractKnowledgeCommand,
)
from noesis.bounded_context.knowledge.application.handlers.queries.get_review_states_handler import (
    GetReviewStatesQuery,
)
from noesis.bounded_context.knowledge.application.handlers.queries.list_review_decisions_handler import (
    ListReviewDecisionsQuery,
)
from noesis.bounded_context.knowledge.application.handlers.queries.list_review_queue_handler import (
    ListReviewQueueQuery,
)
from noesis.bounded_context.knowledge.application.services.review_support import reviewable_state
from noesis.bounded_context.knowledge.domain.value_objects import (
    Actor,
    AssertionPredicateEnum,
    Key,
    RecordId,
    RecordTypeEnum,
    ReviewableRecordTypeEnum,
    Tag,
)
from noesis.core import Environment
from noesis.interfaces.cli import output
from noesis.interfaces.cli.actor import resolve_actor
from noesis.interfaces.cli.bootstrap import KnowledgeHandlers, with_auto_approve, with_knowledge
from noesis.interfaces.cli.options import JsonOption
from noesis.interfaces.cli.record_inputs import usage
from noesis.interfaces.cli.responses import (
    ReviewAcceptResponse,
    ReviewAutoApproveResponse,
    ReviewBulkAcceptResponse,
    ReviewLogResponse,
    ReviewQueueResponse,
    ReviewRepairResponse,
    ReviewRetractResponse,
)
from noesis.interfaces.cli.state import cli_state
from noesis.interfaces.cli.user_presence import require_user_presence

review_app: typer.Typer = typer.Typer(
    help="Review what agents proposed: the queue, accept, auto-approve, retract, the log and repair.",
    no_args_is_help=True,
)

DEFAULT_QUEUE_LIMIT: int = 50

YesOption = Annotated[
    bool, typer.Option("--yes", help="Apply the decision (without it, only preview it).")
]
ReasonOption = Annotated[str | None, typer.Option("--reason", help="Why; stored on the decision.")]


async def _state_of(
    handlers: KnowledgeHandlers, space_key: Key, record_id: RecordId
) -> ReviewStateDto:
    """The review state of the record a transition targets.

    Raises:
        RecordNotFoundError: Unknown id, or a record of another space.
        RecordNotReviewableError: The record's type has no status.
    """
    states: list[ReviewStateDto] = await handlers.get_review_states.handle(
        GetReviewStatesQuery(space_key=space_key, record_ids=(record_id,))
    )
    return reviewable_state(states, record_id)


@review_app.command("queue")
def queue(
    context: typer.Context,
    project: Annotated[
        str | None,
        typer.Option("--project", help="This project's items plus the space-wide ones."),
    ] = None,
    global_only: Annotated[bool, typer.Option("--global", help="Only space-wide items.")] = False,
    record_type: Annotated[
        ReviewableRecordTypeEnum | None,
        typer.Option("--type", help="Only knowledge or only assertions."),
    ] = None,
    predicate: Annotated[
        AssertionPredicateEnum | None,
        typer.Option("--predicate", help="Only assertions with this predicate."),
    ] = None,
    limit: Annotated[
        int,
        typer.Option("--limit", min=1, show_default=True, help="Page size (a positive integer)."),
    ] = DEFAULT_QUEUE_LIMIT,
    cursor: Annotated[
        str | None, typer.Option("--cursor", help="The previous page's next_cursor.")
    ] = None,
    as_json: JsonOption = False,
) -> None:
    """List proposed knowledge and assertions, ascending id, and who may decide each."""
    if project is not None and global_only:
        raise usage(context, "--project and --global exclude each other.", "--global")
    env: Environment = cli_state(context).environment()
    query = ListReviewQueueQuery(
        space_key=Key(value=env.knowledge.knowledge_space),
        actor=resolve_actor(env.identity),
        project=Key(value=project) if project else None,
        global_only=global_only,
        record_type=RecordTypeEnum(record_type) if record_type else None,
        predicate=predicate,
        limit=limit,
        cursor=cursor,
    )
    page: ReviewQueuePageDto = asyncio.run(
        with_knowledge(env, lambda handlers: handlers.list_review_queue.handle(query))
    )
    output.emit(ReviewQueueResponse.from_dto(page))


REVISION_PATTERN: re.Pattern[str] = re.compile(r"[0-9]+")


def _parse_ref(context: typer.Context, ref: str) -> tuple[str, int | None]:
    """Split `<ID>[@<REV>]`; the revision is ASCII digits, at least 1."""
    record_id, at, revision = ref.partition("@")
    if not record_id or (at and (not REVISION_PATTERN.fullmatch(revision) or int(revision) < 1)):
        raise usage(context, f"{ref!r} is not <ID> or <ID>@<REV> (REV is an integer >= 1).", "ID")
    return record_id, int(revision) if at else None


def _check_retract_usage(context: typer.Context, reason: str, idempotency_key: str | None) -> None:
    if not reason.strip():
        raise usage(context, "Give a non-empty reason.", "--reason")
    _check_key(context, idempotency_key)


def _check_key(context: typer.Context, idempotency_key: str | None) -> None:
    if idempotency_key is not None and not idempotency_key.strip():
        raise usage(context, "--idempotency-key must not be blank.", "--idempotency-key")


def _check_accept_usage(
    context: typer.Context,
    refs: list[str],
    tag: str | None,
    all_records: bool,
    expected_revision: int | None,
    idempotency_key: str | None,
) -> list[tuple[str, int | None]] | None:
    """Validate the shape of `review accept`; the parsed `(id, revision)` pairs, or None for bulk."""
    _check_key(context, idempotency_key)
    if tag is None and not all_records:
        if not refs:
            raise usage(context, "Give a record id, or --tag with --all.", "ID")
        parsed: list[tuple[str, int | None]] = [_parse_ref(context, ref) for ref in refs]
        ids: list[str] = [record_id for record_id, _ in parsed]
        if len(set(ids)) != len(ids):
            raise usage(context, "A record id appears more than once.", "ID")
        if expected_revision is not None and any(rev is not None for _, rev in parsed):
            raise usage(
                context,
                "<ID>@<REV> and --expected-revision exclude each other.",
                "--expected-revision",
            )
        if len(parsed) > 1 and expected_revision is not None:
            raise usage(
                context,
                "--expected-revision needs one record; use <ID>@<REV>.",
                "--expected-revision",
            )
        if len(parsed) > 1 and idempotency_key is not None:
            raise usage(
                context,
                "--idempotency-key needs one record; each record derives its own key.",
                "--idempotency-key",
            )
        if expected_revision is not None:
            parsed = [(parsed[0][0], expected_revision)]
        return parsed
    if tag is None or not all_records:
        raise usage(context, "The bulk accept needs both --tag and --all.", "--tag")
    if refs:
        raise usage(context, "--tag cannot be combined with a record id.", "ID")
    if expected_revision is not None:
        raise usage(context, "--expected-revision does not apply to --tag.", "--expected-revision")
    if idempotency_key is not None:
        raise usage(context, "--idempotency-key does not apply to --tag.", "--idempotency-key")
    return None


@review_app.command("accept")
def accept(
    context: typer.Context,
    record_ids: Annotated[
        list[str] | None,
        typer.Argument(
            metavar="[ID[@REV]]...",
            help="Knowledge or assertion to accept; knowledge needs the head revision: ID@REV.",
        ),
    ] = None,
    expected_revision: Annotated[
        int | None,
        typer.Option(
            "--expected-revision",
            min=1,
            help="One knowledge record: the head revision you judged (same as ID@REV).",
        ),
    ] = None,
    reason: ReasonOption = None,
    yes: YesOption = False,
    idempotency_key: Annotated[
        str | None,
        typer.Option(
            "--idempotency-key",
            help="One record: key of this decision (default: derived from the request).",
        ),
    ] = None,
    tag: Annotated[
        str | None,
        typer.Option("--tag", help="Bulk accept: every proposed knowledge record with this tag."),
    ] = None,
    all_records: Annotated[
        bool, typer.Option("--all", help="Bulk accept: confirms the whole tag.")
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """Accept proposed records (ID@REV ...), or (--tag T --all) every proposed record with a tag.

    Records are decided in the order given, each on its own; --reason applies to all. If any
    fails the exit code is 1 and the error lists every record's outcome. A retry of the same
    request replays, so it never decides twice. Without --yes nothing is written: the result
    shows what would happen. Only the user applies the bulk accept, in a terminal.
    """
    refs: list[tuple[str, int | None]] | None = _check_accept_usage(
        context, record_ids or [], tag, all_records, expected_revision, idempotency_key
    )
    env: Environment = cli_state(context).environment()
    actor: Actor = resolve_actor(env.identity)
    require_user_presence(actor, applying=yes)
    space_key: Key = Key(value=env.knowledge.knowledge_space)
    if refs is None:
        bulk_command = BulkAcceptKnowledgeByTagCommand(
            space_key=space_key,
            actor=actor,
            tag=Tag(value=tag or ""),
            reason=reason,
            apply=yes,
        )
        bulk_result: BulkAcceptResultDto = asyncio.run(
            with_knowledge(env, lambda handlers: handlers.bulk_accept.handle(bulk_command))
        )
        output.emit(ReviewBulkAcceptResponse.from_dto(bulk_result))
        return
    command = AcceptRecordsCommand(
        space_key=space_key,
        actor=actor,
        targets=tuple(
            AcceptTarget(record_id=RecordId(value=record_id), expected_revision=revision)
            for record_id, revision in refs
        ),
        reason=reason,
        apply=yes,
        idempotency_key=idempotency_key,
    )
    result: AcceptManyResultDto = asyncio.run(
        with_knowledge(env, lambda handlers: handlers.accept_records.handle(command))
    )
    output.emit(ReviewAcceptResponse.from_dto(result))


@review_app.command("retract")
def retract(
    context: typer.Context,
    record_id: Annotated[str, typer.Argument(help="Id of the knowledge or assertion.")],
    reason: Annotated[str, typer.Option("--reason", help="Why (required; stored).")],
    yes: YesOption = False,
    idempotency_key: Annotated[
        str | None,
        typer.Option(
            "--idempotency-key", help="Key of this decision (default: derived from the request)."
        ),
    ] = None,
    as_json: JsonOption = False,
) -> None:
    """Reject a proposed record or retract an accepted one; nothing is deleted.

    Without --yes nothing is written: the result shows what would happen.
    """
    _check_retract_usage(context, reason, idempotency_key)
    env: Environment = cli_state(context).environment()
    actor: Actor = resolve_actor(env.identity)
    require_user_presence(actor, applying=yes)
    space_key: Key = Key(value=env.knowledge.knowledge_space)
    target: RecordId = RecordId(value=record_id)

    async def run(handlers: KnowledgeHandlers) -> RetractResultDto:
        state: ReviewStateDto = await _state_of(handlers, space_key, target)
        if state.record_type == RecordTypeEnum.KNOWLEDGE.value:
            return await handlers.retract_knowledge.handle(
                RetractKnowledgeCommand(
                    space_key=space_key,
                    actor=actor,
                    apply=yes,
                    idempotency_key=idempotency_key,
                    record_id=target,
                    reason=reason,
                )
            )
        return await handlers.retract_assertion.handle(
            RetractAssertionCommand(
                space_key=space_key,
                actor=actor,
                apply=yes,
                idempotency_key=idempotency_key,
                assertion_id=target,
                reason=reason,
            )
        )

    result: RetractResultDto = asyncio.run(with_knowledge(env, run))
    output.emit(ReviewRetractResponse.from_dto(result))


@review_app.command("log")
def log(
    context: typer.Context,
    record_id: Annotated[str, typer.Argument(help="Id of the record.")],
    as_json: JsonOption = False,
) -> None:
    """Show the decisions taken on a record, ordered by sequence."""
    env: Environment = cli_state(context).environment()
    query = ListReviewDecisionsQuery(
        space_key=Key(value=env.knowledge.knowledge_space), record_id=RecordId(value=record_id)
    )
    decisions: list[ReviewDecisionDto] = asyncio.run(
        with_knowledge(env, lambda handlers: handlers.list_review_decisions.handle(query))
    )
    output.emit(ReviewLogResponse.from_dtos(decisions))


@review_app.command("repair")
def repair(
    context: typer.Context,
    yes: YesOption = False,
    as_json: JsonOption = False,
) -> None:
    """Run every supersession effect that is still pending (a crash can leave one behind).

    Without --yes it only lists them.
    """
    env: Environment = cli_state(context).environment()
    command = RepairSupersessionEffectsCommand(
        space_key=Key(value=env.knowledge.knowledge_space),
        actor=resolve_actor(env.identity),
        apply=yes,
    )
    result: RepairResultDto = asyncio.run(
        with_knowledge(env, lambda handlers: handlers.repair_supersession.handle(command))
    )
    output.emit(ReviewRepairResponse.from_dto(result))


@review_app.command("auto-approve")
def auto_approve(
    context: typer.Context,
    project: Annotated[
        str | None,
        typer.Option(
            "--project", help="Only this project's records (space-wide ones are skipped)."
        ),
    ] = None,
    limit: Annotated[
        int,
        typer.Option("--limit", min=1, show_default=True, help="Most records judged per run."),
    ] = DEFAULT_QUEUE_LIMIT,
    cursor: Annotated[
        str | None, typer.Option("--cursor", help="The previous run's next_cursor.")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview explicitly (the default; excludes --yes).")
    ] = False,
    yes: YesOption = False,
    as_json: JsonOption = False,
) -> None:
    """Accept the clean proposed knowledge: no duplicate, conflict or doubt about its origin.

    Without --yes nothing is written: the result shows what would happen. Records that
    resemble an authoritative one are reported (`revise`), never accepted. Each accepted
    record is audited with basis `auto_approval`; `noesis review retract` undoes one.
    """
    if dry_run and yes:
        raise usage(context, "--dry-run and --yes exclude each other.", "--dry-run")
    if project is not None and not project.strip():
        raise usage(context, "--project must not be blank.", "--project")
    if cursor is not None and not cursor.strip():
        raise usage(context, "--cursor must not be blank.", "--cursor")
    env: Environment = cli_state(context).environment()
    actor: Actor = resolve_actor(env.identity)
    require_user_presence(actor, applying=yes)
    command = AutoApproveKnowledgeCommand(
        space_key=Key(value=env.knowledge.knowledge_space),
        invoker=actor,
        project=Key(value=project.strip()) if project else None,
        limit=limit,
        cursor=cursor.strip() if cursor else None,
        apply=yes,
    )
    result: AutoApproveResultDto = asyncio.run(
        with_auto_approve(env, lambda handler: handler.handle(command))
    )
    output.emit(ReviewAutoApproveResponse.from_dto(result))
