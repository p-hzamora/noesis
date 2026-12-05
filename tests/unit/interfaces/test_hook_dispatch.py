"""A flush hook records the commits made since the session last looked, then flushes."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from noesis.bounded_context.capture.application.handlers.commands import (
    FlushCaptureCommand,
    RecordNewCommitsCommand,
)
from noesis.interfaces.cli.commands import hook_commands

pytestmark = pytest.mark.unit

CWD = Path("/work/demo")


class _Handler:
    def __init__(self, calls: list[str], name: str, *, fail: bool = False) -> None:
        self._calls: list[str] = calls
        self._name: str = name
        self._fail: bool = fail
        self.actions: list[Any] = []

    async def handle(self, action: Any) -> Any:
        self._calls.append(self._name)
        self.actions.append(action)
        if self._fail:
            raise RuntimeError("boom")
        return SimpleNamespace(session_id="resolved")


def _handlers(calls: list[str], *, record_fails: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        resolve=_Handler(calls, "resolve"),
        record_new_commits=_Handler(calls, "record", fail=record_fails),
        flush=_Handler(calls, "flush"),
        record_commit=_Handler(calls, "record_commit"),
    )


def _flush() -> FlushCaptureCommand:
    return FlushCaptureCommand(session_id="hint", transcript_path=Path("/t.jsonl"), final=False)


async def test_record_runs_before_flush_under_the_resolved_session() -> None:
    calls: list[str] = []
    handlers = _handlers(calls)

    await hook_commands._dispatch(handlers, _flush(), CWD)  # type: ignore[arg-type]

    assert calls == ["resolve", "record", "flush"]
    assert handlers.record_new_commits.actions == [
        RecordNewCommitsCommand(session_id="resolved", cwd=CWD)
    ]
    assert handlers.flush.actions[0].session_id == "resolved"


async def test_a_failing_record_is_logged_and_the_flush_still_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    failures: list[BaseException] = []
    monkeypatch.setattr(hook_commands, "_log_failure", lambda _env, error: failures.append(error))
    handlers = _handlers(calls, record_fails=True)

    await hook_commands._dispatch(handlers, _flush(), CWD)  # type: ignore[arg-type]

    assert calls == ["resolve", "record", "flush"]
    assert len(failures) == 1
