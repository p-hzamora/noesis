from noesis.bounded_context.capture.infrastructure.outbound.agent_hooks import (
    CODEX_DIALECT,
    installed_commands,
    with_noesis,
    without_noesis,
)
from noesis.shared_kernel.domain import JsonObject

CODEX_COMMAND = "/bin/noesis hook codex"


def test_codex_registers_stop_and_session_end_without_filters() -> None:
    settings: JsonObject = with_noesis({}, CODEX_COMMAND, CODEX_DIALECT)

    assert settings == {
        "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": CODEX_COMMAND}]}],
            "SessionEnd": [
                {"hooks": [{"type": "command", "command": CODEX_COMMAND, "timeout": 3}]}
            ],
        }
    }


def test_removing_codex_hooks_keeps_the_claude_and_foreign_ones() -> None:
    other: JsonObject = {
        "hooks": [
            {"type": "command", "command": "/bin/noesis hook claude-code"},
            {"type": "command", "command": "notify"},
        ]
    }
    settings: JsonObject = with_noesis({"hooks": {"Stop": [other]}}, CODEX_COMMAND, CODEX_DIALECT)

    assert without_noesis(settings, CODEX_DIALECT) == {"hooks": {"Stop": [other]}}
    assert installed_commands(settings, CODEX_DIALECT)["Stop"] == [CODEX_COMMAND]
