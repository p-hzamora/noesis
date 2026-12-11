import json
from pathlib import Path

import pytest

from noesis.bounded_context.knowledge.domain.value_objects import CurationSubtypes
from noesis.bounded_context.knowledge.infrastructure.outbound.curation import (
    CodexCliCuratorAdapter,
)
from noesis.bounded_context.knowledge.infrastructure.outbound.curation.candidate_answer_schema import (
    response_json_schema,
)
from noesis.bounded_context.knowledge.infrastructure.outbound.curation.codex_cli_curator_adapter import (
    strict_json_schema,
)
from noesis.core import CuratorAgentEnum
from noesis.interfaces.cli.bootstrap.curator_factory import CURATOR_FACTORIES

SUBTYPES = CurationSubtypes(experience=frozenset({"session"}), knowledge=frozenset({"gotcha"}))


def test_every_curator_agent_has_a_factory() -> None:
    assert set(CURATOR_FACTORIES) == set(CuratorAgentEnum)


def test_the_schema_requires_every_property() -> None:
    schema = json.loads(strict_json_schema(response_json_schema(SUBTYPES)))
    entry = schema["$defs"]["CandidateEntryModel"]

    assert entry["required"] == list(entry["properties"])
    assert entry["properties"]["subtype"]["type"] == ["string", "null"]
    assert "default" not in json.dumps(schema)


def test_the_run_is_isolated(tmp_path: Path) -> None:
    adapter = CodexCliCuratorAdapter(
        codex_bin="codex", model="m", timeout_seconds=1, system_prompt="s"
    )

    command = adapter.command(tmp_path)

    assert command[:2] == ["codex", "exec"]
    assert command[command.index("--sandbox") + 1] == "read-only"
    assert {"--ephemeral", "--ignore-user-config", "hooks", "shell_tool"} <= set(command)
    assert command[-3:] == ["--model", "m", "-"]


@pytest.mark.parametrize("subtypes", [SUBTYPES])
def test_the_prompt_goes_on_stdin(tmp_path: Path, subtypes: CurationSubtypes) -> None:
    adapter = CodexCliCuratorAdapter(
        codex_bin="codex", model="", timeout_seconds=1, system_prompt="secret prompt"
    )

    assert "secret prompt" not in adapter.command(tmp_path)
