"""Which agent runs the curator (`NOESIS_CURATOR_AGENT`).

To add one: write its `ICurator` adapter, add a `CuratorAgentEnum` value and one entry to
`CURATOR_FACTORIES`.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from noesis.bounded_context.knowledge.application.ports.curation import ICurator
from noesis.bounded_context.knowledge.infrastructure.outbound.curation import (
    ClaudeCliCuratorAdapter,
    CodexCliCuratorAdapter,
)
from noesis.core import CuratorAgentEnum, Environment


@dataclass(frozen=True, slots=True, kw_only=True)
class CuratorFactory:
    """How to run the curator with one agent.

    Attributes:
        executable: The CLI it needs, from the settings (`doctor` checks it).
        build: The curator, from the settings and the system prompt.
        purpose: What `doctor` says the executable is for.
    """

    executable: Callable[[Environment], str]
    build: Callable[[Environment, str], ICurator]
    purpose: str


def _claude(environment: Environment, system_prompt: str) -> ICurator:
    return ClaudeCliCuratorAdapter(
        claude_bin=environment.curator.claude_bin,
        model=environment.curator.model,
        max_budget_usd=environment.curator.max_budget_usd,
        timeout_seconds=environment.curator.timeout_seconds,
        system_prompt=system_prompt,
    )


def _codex(environment: Environment, system_prompt: str) -> ICurator:
    return CodexCliCuratorAdapter(
        codex_bin=environment.curator.codex_bin,
        model=environment.curator.model,
        timeout_seconds=environment.curator.timeout_seconds,
        system_prompt=system_prompt,
    )


CURATOR_FACTORIES: Mapping[CuratorAgentEnum, CuratorFactory] = {
    CuratorAgentEnum.CLAUDE: CuratorFactory(
        executable=lambda environment: environment.curator.claude_bin,
        build=_claude,
        purpose="the Claude Code CLI runs the curator",
    ),
    CuratorAgentEnum.CODEX: CuratorFactory(
        executable=lambda environment: environment.curator.codex_bin,
        build=_codex,
        purpose="the Codex CLI runs the curator",
    ),
}


def curator_factory(environment: Environment) -> CuratorFactory:
    """The factory of the configured curator agent."""
    return CURATOR_FACTORIES[environment.curator.agent]
