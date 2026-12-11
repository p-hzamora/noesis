"""Agent hook registration."""

from .hook_settings import (
    CLAUDE_CODE_DIALECT,
    CODEX_DIALECT,
    CODEX_HOOK_SUBCOMMAND,
    HOOK_SPECS,
    HOOK_SUBCOMMAND,
    HookDialect,
    HookSpec,
    installed_commands,
    is_noesis_handler,
    with_noesis,
    without_noesis,
)
from .json_hook_settings_adapter import JsonHookSettingsAdapter

__all__ = [
    "CLAUDE_CODE_DIALECT",
    "CODEX_DIALECT",
    "CODEX_HOOK_SUBCOMMAND",
    "HOOK_SPECS",
    "HOOK_SUBCOMMAND",
    "HookDialect",
    "HookSpec",
    "JsonHookSettingsAdapter",
    "installed_commands",
    "is_noesis_handler",
    "with_noesis",
    "without_noesis",
]
