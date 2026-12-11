import json
from pathlib import Path
from typing import Any

import pytest

from noesis.bounded_context.capture.infrastructure.outbound.transcript import (
    CodexTranscriptReaderAdapter,
)


def message(role: str, text: str) -> dict[str, Any]:
    kind = "input_text" if role == "user" else "output_text"
    return {"type": "message", "role": role, "content": [{"type": kind, "text": text}]}


def item(**fields: Any) -> dict[str, Any]:
    return {"type": "item_completed", "item": fields}


def rollout(tmp_path: Path, *payloads: dict[str, Any]) -> Path:
    path = tmp_path / "rollout.jsonl"
    path.write_text("".join(json.dumps({"payload": p}) + "\n" for p in payloads))
    return path


async def test_goal_and_excerpt_skip_what_codex_injected(tmp_path: Path) -> None:
    path = rollout(
        tmp_path,
        message("user", "# AGENTS.md instructions for /repo"),
        message("user", "<environment_context>\n</environment_context>"),
        message("developer", "system rules"),
        message("user", "fix the retry bug"),
        message("assistant", "Fixed it."),
    )

    snapshot = await CodexTranscriptReaderAdapter().read(path, since_offset=0)

    assert snapshot is not None
    assert snapshot.goal == "fix the retry bug"
    assert snapshot.excerpt == "U: fix the retry bug\nA: Fixed it."
    assert not snapshot.has_real_work


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (item(type="FileChange", status="completed"), True),
        (item(type="FileChange", status="failed"), False),
        (
            item(
                type="CommandExecution",
                status="completed",
                command=["/bin/zsh", "-lc", "git commit -m x"],
            ),
            True,
        ),
        (
            item(type="CommandExecution", status="completed", command=["/bin/zsh", "-lc", "ls"]),
            False,
        ),
        (
            {"type": "custom_tool_call", "name": "exec", "input": "await tools.apply_patch(p)"},
            True,
        ),
    ],
)
async def test_real_work_is_a_file_change_or_a_commit(
    tmp_path: Path, payload: dict[str, Any], expected: bool
) -> None:
    snapshot = await CodexTranscriptReaderAdapter().read(rollout(tmp_path, payload), since_offset=0)

    assert snapshot is not None
    assert snapshot.has_real_work is expected


async def test_a_missing_rollout_reads_as_none(tmp_path: Path) -> None:
    assert await CodexTranscriptReaderAdapter().read(tmp_path / "gone", since_offset=0) is None
