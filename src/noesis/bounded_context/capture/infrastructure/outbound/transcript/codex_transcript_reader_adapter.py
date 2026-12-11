"""`ITranscriptReader` for Codex's rollout JSONL (`$CODEX_HOME/sessions/**/rollout-*.jsonl`).

The format is not a public contract, so every line and field is optional here. Codex puts its own
context (AGENTS.md, environment, skills) in `user` messages; those are not what a person wrote.
"""

import json
from collections.abc import Iterator
from pathlib import Path

from noesis.bounded_context.capture.application.dtos import TranscriptSnapshotDto
from noesis.bounded_context.capture.application.ports.transcript import ITranscriptReader
from noesis.utils import is_git_commit

from .transcript_text import Prose, excerpt_of, goal_of

INJECTED_PREFIXES: tuple[str, ...] = ("<", "# AGENTS.md instructions")
PATCH_CALL: str = "tools.apply_patch("


def _payloads(raw: bytes) -> Iterator[dict[str, object]]:
    """The payload object of every parsable line."""
    for line in raw.decode("utf-8", errors="replace").splitlines():
        try:
            entry: object = json.loads(line)
        except json.JSONDecodeError:
            continue
        payload: object = entry.get("payload") if isinstance(entry, dict) else None
        if isinstance(payload, dict):
            yield payload


def _is_work(payload: dict[str, object]) -> bool:
    """The agent changed a file or ran a git commit."""
    match payload:
        case {"type": "item_completed", "item": {"type": "FileChange", "status": "completed"}}:
            return True
        case {
            "type": "item_completed",
            "item": {"type": "CommandExecution", "status": "completed", "command": [*_, script]},
        }:
            return is_git_commit(str(script))
        case {"type": "custom_tool_call", "name": "apply_patch"}:
            return True
        case {"type": "custom_tool_call", "input": str(source)}:
            return PATCH_CALL in source
        case _:
            return False


def _prose(raw: bytes) -> list[Prose]:
    """User prompts and assistant prose, in order."""
    found: list[Prose] = []
    for payload in _payloads(raw):
        match payload:
            case {"type": "message", "role": "user" | "assistant" as role, "content": [*blocks]}:
                for block in blocks:
                    match block:
                        case {"text": str(text)} if text.strip() and not (
                            role == "user" and text.lstrip().startswith(INJECTED_PREFIXES)
                        ):
                            found.append((str(role), text))
    return found


class CodexTranscriptReaderAdapter(ITranscriptReader):
    """Reads Codex rollout files."""

    async def read(self, path: Path | None, *, since_offset: int) -> TranscriptSnapshotDto | None:
        """Snapshot; an offset past the end (the file was rewritten) rescans everything."""
        if path is None:
            return None
        try:
            raw: bytes = path.read_bytes()
        except OSError:
            return None
        start: int = since_offset if 0 <= since_offset <= len(raw) else 0
        fresh: bytes = raw[start:]
        return TranscriptSnapshotDto(
            end_offset=len(raw),
            has_real_work=any(_is_work(payload) for payload in _payloads(fresh)),
            goal=goal_of(_prose(raw)),
            excerpt=excerpt_of(_prose(fresh)),
        )
