"""Settings for the LLM curator that decides what is worth keeping."""

from enum import StrEnum
from pathlib import Path

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from .base_settings import AppBaseSettings


class CuratorRelatedLookupEnum(StrEnum):
    """Whether curated ingestion looks up related records before judging.

    REQUIRED: the lookup must answer, else the brief is parked (fail closed).
    OFF: no lookup; the curator gets no related records.
    """

    REQUIRED = "required"
    OFF = "off"


class CuratorAgentEnum(StrEnum):
    """Which agent CLI runs the curator."""

    CLAUDE = "claude"
    CODEX = "codex"


class CuratorSettings(AppBaseSettings):
    """Curator run settings.

    Attributes:
        agent: Agent CLI that runs the curator: `claude` (default) or `codex`
            (`NOESIS_CURATOR_AGENT`).
        claude_bin: The `claude` executable (`NOESIS_CURATOR_CLAUDE_BIN`).
        codex_bin: The `codex` executable (`NOESIS_CURATOR_CODEX_BIN`).
        model: Model alias or id; empty uses the agent's default (`NOESIS_CURATOR_MODEL`).
        max_budget_usd: Spend cap for one Claude run (`NOESIS_CURATOR_MAX_BUDGET_USD`).
        timeout_seconds: Time limit for one run (`NOESIS_CURATOR_TIMEOUT_SECONDS`).
        retry_seconds: Pause before the single automatic retry (`NOESIS_CURATOR_RETRY_SECONDS`).
        related_lookup: `required` (default) or `off`: whether curated ingestion looks up
            related records first (`NOESIS_CURATOR_RELATED_LOOKUP`); any other value is invalid.
        system_prompt_file: Your own system prompt instead of the packaged one
            (`NOESIS_CURATOR_SYSTEM_PROMPT_FILE`); unset uses the packaged prompt.
    """

    model_config = SettingsConfigDict(env_prefix="NOESIS_CURATOR_")

    agent: CuratorAgentEnum = CuratorAgentEnum.CLAUDE
    claude_bin: str = "claude"
    codex_bin: str = "codex"
    model: str = ""
    max_budget_usd: float = Field(default=0.5, gt=0)
    timeout_seconds: float = Field(default=300.0, gt=0)
    retry_seconds: float = Field(default=30.0, ge=0)
    related_lookup: CuratorRelatedLookupEnum = CuratorRelatedLookupEnum.REQUIRED
    system_prompt_file: Path | None = None
