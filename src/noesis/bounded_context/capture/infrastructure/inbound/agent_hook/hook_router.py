"""Translates agent hook events into Capture commands."""

from collections.abc import Callable

from noesis.bounded_context.capture.application.handlers.commands import (
    FlushCaptureCommand,
    RecordCommitCommand,
)
from noesis.utils import commit_directory, is_git_commit

from .hook_payload import AgentHookPayload

type CaptureCommand = RecordCommitCommand | FlushCaptureCommand
type _EventHandler = Callable[[AgentHookPayload], CaptureCommand | None]


def route(payload: AgentHookPayload) -> CaptureCommand | None:
    """The capture command for this hook event, or None when the event is irrelevant."""
    if not payload.session_id:
        return None
    handler = _HANDLERS.get(payload.hook_event_name)
    return handler(payload) if handler else None


def _post_tool_use(payload: AgentHookPayload) -> RecordCommitCommand | None:
    """Counts only a Bash call that really ran `git commit` (the hook's `if` matcher is
    best-effort, so it is checked again here)."""
    if payload.tool_name != "Bash" or not is_git_commit(payload.command):
        return None
    return RecordCommitCommand(
        session_id=payload.session_id,
        cwd=payload.cwd,
        worktree_hint=commit_directory(payload.command, payload.cwd),
    )


def _stop(payload: AgentHookPayload) -> FlushCaptureCommand:
    return FlushCaptureCommand(
        session_id=payload.session_id, transcript_path=payload.transcript_path, final=False
    )


def _session_end(payload: AgentHookPayload) -> FlushCaptureCommand:
    return FlushCaptureCommand(
        session_id=payload.session_id, transcript_path=payload.transcript_path, final=True
    )


_HANDLERS: dict[str, _EventHandler] = {
    "PostToolUse": _post_tool_use,
    "Stop": _stop,
    "SessionEnd": _session_end,
}
