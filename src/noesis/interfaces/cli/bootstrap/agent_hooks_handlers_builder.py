"""Wires the Capture context's agent-hook handlers."""

from dataclasses import dataclass
from pathlib import Path

from noesis.bounded_context.capture.application.handlers.commands import (
    InstallAgentHooksHandler,
    UninstallAgentHooksHandler,
)
from noesis.bounded_context.capture.application.handlers.queries import (
    GetAgentHooksStatusHandler,
)
from noesis.bounded_context.capture.application.ports.agent_hooks import IAgentHookRegistry
from noesis.bounded_context.capture.infrastructure.outbound.agent_hooks import (
    CLAUDE_CODE_DIALECT,
    CODEX_DIALECT,
    HookDialect,
    JsonHookSettingsAdapter,
)
from noesis.core import ClaudeCodeSettings

CODEX_HOOKS_FILE_NAME: str = "hooks.json"


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentHooksHandlers:
    """The agent-hook actions of the Capture context, wired.

    Attributes:
        install: Register the noesis hooks.
        uninstall: Remove the noesis hooks.
        status: Show which hooks are registered.
    """

    install: InstallAgentHooksHandler
    uninstall: UninstallAgentHooksHandler
    status: GetAgentHooksStatusHandler


def build_agent_hooks(
    claude_code: ClaudeCodeSettings, *, settings_file: Path | None = None
) -> AgentHooksHandlers:
    """Wire the agent-hook handlers for Claude Code's settings file.

    Args:
        claude_code: Where Claude Code keeps its settings (names the default file).
        settings_file: Settings file to edit instead of the default (`--settings`).

    Returns:
        The wired handlers.
    """
    return _wire(settings_file or claude_code.settings_file, CLAUDE_CODE_DIALECT)


def build_codex_hooks(codex_home: Path, *, settings_file: Path | None = None) -> AgentHooksHandlers:
    """Wire the agent-hook handlers for Codex's `hooks.json`.

    Args:
        codex_home: Codex's home folder (names the default file).
        settings_file: Hooks file to edit instead of the default (`--settings`).

    Returns:
        The wired handlers.
    """
    return _wire(settings_file or codex_home / CODEX_HOOKS_FILE_NAME, CODEX_DIALECT)


def _wire(settings_file: Path, dialect: HookDialect) -> AgentHooksHandlers:
    registry: IAgentHookRegistry = JsonHookSettingsAdapter(settings_file.expanduser(), dialect)
    return AgentHooksHandlers(
        install=InstallAgentHooksHandler(registry=registry),
        uninstall=UninstallAgentHooksHandler(registry=registry),
        status=GetAgentHooksStatusHandler(registry=registry),
    )
