"""`noesis hook <agent>`: entry points called by agent hooks. They never fail the session."""

import asyncio
import json
import os
import sys
import time
import traceback
from pathlib import Path

import typer
from pydantic import ValidationError

from noesis.bounded_context.capture.application.handlers.commands import (
    RecordCommitCommand,
    RecordNewCommitsCommand,
)
from noesis.bounded_context.capture.application.handlers.queries import ResolveSessionIdentityQuery
from noesis.bounded_context.capture.infrastructure.inbound.agent_hook import (
    AgentHookPayload,
    CaptureCommand,
    route,
)
from noesis.core import (
    Environment,
    default_state_dir,
)
from noesis.interfaces.cli.bootstrap import (
    CAPTURE_FOLDER,
    CaptureAgentEnum,
    CaptureHandlers,
    build_capture,
)
from noesis.interfaces.cli.state import cli_state

RECURSION_GUARD: str = "NOESIS_HOOK"
ERROR_LOG: str = "hook-errors.log"

hook_app: typer.Typer = typer.Typer(
    help="Entry points for agent hooks (read the hook JSON on stdin, always exit 0).",
    no_args_is_help=True,
)


async def _dispatch(
    handlers: CaptureHandlers,
    command: CaptureCommand,
    cwd: Path,
    environment: Environment | None = None,
) -> None:
    """Resolve the session the payload's id stands for in `cwd`'s repository, then run it.

    A flush (Stop, SessionEnd) is preceded by recording the commits made since the session
    last looked, whatever tool made them; a failure of that step is logged and the flush runs.
    """
    identity = await handlers.resolve.handle(
        ResolveSessionIdentityQuery(hint=command.session_id, cwd=cwd)
    )
    command = command.model_copy(update={"session_id": identity.session_id})
    if isinstance(command, RecordCommitCommand):
        await handlers.record_commit.handle(command)
    else:
        try:
            await handlers.record_new_commits.handle(
                RecordNewCommitsCommand(session_id=identity.session_id, cwd=cwd)
            )
        except Exception as error:
            _log_failure(environment, error)
        await handlers.flush.handle(command)


def _log_failure(environment: Environment | None, error: BaseException) -> None:
    """Append the failure to `<state dir>/capture/hook-errors.log`; never raise from here."""
    try:
        folder: Path = (
            environment.runtime.state_dir if environment else default_state_dir()
        ) / CAPTURE_FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / ERROR_LOG).open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {type(error).__name__}: {error}\n")
            handle.write("".join(traceback.format_exception(error)[-3:]))
    except OSError:
        pass


def _handle(context: typer.Context, agent: CaptureAgentEnum) -> None:
    """Read one hook payload from stdin and run what it asks for; never raise."""
    if os.environ.get(RECURSION_GUARD) == "1":  # the curator's own agent run: do nothing
        return
    environment: Environment | None = None
    try:
        payload = AgentHookPayload.model_validate(json.load(sys.stdin))
        command: CaptureCommand | None = route(payload)
        if command is None:
            return
        environment = cli_state(context).environment()
        asyncio.run(_dispatch(build_capture(environment, agent), command, payload.cwd, environment))
    except json.JSONDecodeError, ValidationError:
        return  # not a payload we understand: ignore silently
    except Exception as error:
        _log_failure(environment, error)


@hook_app.command("claude-code")
def claude_code(context: typer.Context) -> None:
    """Handle one Claude Code hook event (PostToolUse git commit, Stop, SessionEnd)."""
    _handle(context, CaptureAgentEnum.CLAUDE_CODE)


@hook_app.command("codex")
def codex(context: typer.Context) -> None:
    """Handle one Codex hook event (Stop, SessionEnd)."""
    try:
        _handle(context, CaptureAgentEnum.CODEX)
    finally:
        sys.stdout.write("{}\n")  # a Codex Stop hook expects JSON on stdout
