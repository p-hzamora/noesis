"""`ICurator` that runs `codex exec` headless with an output schema.

The run is isolated: read-only sandbox, no user config or rules, no hooks, shell, apps or plugins,
no saved session, and an empty working folder. `NOESIS_HOOK=1` is also exported so that, should
any hook still fire, noesis ignores it. Codex has no system prompt flag, so the system prompt is
sent ahead of the run's message, and it has no spend cap.
"""

import asyncio
import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from noesis.bounded_context.knowledge.application.dtos import RelatedRecordDto
from noesis.bounded_context.knowledge.application.ports.curation import ICurator
from noesis.bounded_context.knowledge.domain.value_objects import (
    CurationCandidate,
    CurationSubtypes,
    WorkBrief,
)
from noesis.exceptions import CuratorRunFailedError

from .candidate_answer_schema import candidates_of_answer, response_json_schema
from .claude_cli_curator_adapter import ERROR_TAIL_LENGTH, RECURSION_GUARD, render_user_prompt

DISABLED_FEATURES: tuple[str, ...] = (
    "hooks", "shell_tool", "unified_exec", "apps", "plugins", "multi_agent",
)  # fmt: skip


def strict_json_schema(schema: str) -> str:
    """The answer schema as OpenAI structured outputs accept it.

    Every property is required (optional ones stay nullable), defaults are dropped, and the
    `subtype` enum states its types.
    """

    def tighten(node: Any) -> Any:
        if isinstance(node, list):
            return [tighten(item) for item in node]
        if not isinstance(node, dict):
            return node
        result: dict[str, Any] = {k: tighten(v) for k, v in node.items() if k != "default"}
        if isinstance(result.get("properties"), dict):
            result["required"] = list(result["properties"])
            result["additionalProperties"] = False
        if "enum" in result and "type" not in result:
            result["type"] = ["string", "null"]
        return result

    return json.dumps(tighten(json.loads(schema)))


class CodexCliCuratorAdapter(ICurator):
    """Runs `codex exec --output-schema ...` and reads the last message."""

    def __init__(
        self,
        *,
        codex_bin: str,
        model: str,
        timeout_seconds: float,
        system_prompt: str,
        environment: Mapping[str, str] | None = None,
    ) -> None:
        self._codex_bin: str = codex_bin
        self._model: str = model
        self._timeout_seconds: float = timeout_seconds
        self._system_prompt: str = system_prompt
        self._environment: Mapping[str, str] = (
            environment if environment is not None else os.environ
        )

    def command(self, folder: Path) -> list[str]:
        """The argument vector of one run in `folder` (the prompt goes on stdin)."""
        arguments: list[str] = [
            self._codex_bin, "exec",
            "--ephemeral",
            "--sandbox", "read-only",
            "--skip-git-repo-check",
            "--ignore-user-config",
            "--ignore-rules",
            "--cd", str(folder),
            "--output-schema", str(folder / "schema.json"),
            "--output-last-message", str(folder / "answer.json"),
        ]  # fmt: skip
        for feature in DISABLED_FEATURES:
            arguments += ["--disable", feature]
        if self._model:
            arguments += ["--model", self._model]
        return [*arguments, "-"]

    async def judge(
        self, brief: WorkBrief, related: Sequence[RelatedRecordDto], subtypes: CurationSubtypes
    ) -> tuple[CurationCandidate, ...]:
        """Run the curator once.

        Raises:
            CuratorRunFailedError: The CLI is missing, timed out, failed, or answered without a
                usable structured output (not JSON, or no `candidates` list).
        """
        prompt: str = f"{self._system_prompt}\n\n{render_user_prompt(brief, related, subtypes)}"
        with tempfile.TemporaryDirectory(prefix="noesis-curator-") as name:
            folder: Path = Path(name)
            (folder / "schema.json").write_text(
                strict_json_schema(response_json_schema(subtypes)), encoding="utf-8"
            )
            await self._run(prompt.encode("utf-8"), folder)
            try:
                answer: object = json.loads((folder / "answer.json").read_bytes())
            except (OSError, ValueError) as error:
                raise CuratorRunFailedError("The curator did not write a JSON answer.") from error
        candidates: tuple[CurationCandidate, ...] | None = candidates_of_answer(answer)
        if candidates is None:
            raise CuratorRunFailedError(
                "The curator answer has no `candidates` list.",
                next_steps=["Run `noesis doctor`; check the curator settings."],
            )
        return candidates

    async def _run(self, prompt: bytes, folder: Path) -> None:
        """Start the CLI, feed the prompt, and require a successful exit."""
        try:
            process: asyncio.subprocess.Process = await asyncio.create_subprocess_exec(
                *self.command(folder),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**self._environment, **RECURSION_GUARD},
            )
        except OSError as error:
            raise CuratorRunFailedError(
                f"Cannot start the curator `{self._codex_bin}`: {error}",
                {"codex_bin": self._codex_bin},
                next_steps=["Install Codex or set NOESIS_CURATOR_CODEX_BIN (`noesis doctor`)."],
            ) from error
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(prompt), self._timeout_seconds
            )
        except TimeoutError as error:
            process.kill()
            await process.wait()
            raise CuratorRunFailedError(
                f"The curator timed out after {self._timeout_seconds:.0f}s.",
                next_steps=["Raise NOESIS_CURATOR_TIMEOUT_SECONDS or retry later."],
            ) from error
        if process.returncode != 0:
            tail: str = (stderr or stdout).decode("utf-8", errors="replace").strip()
            raise CuratorRunFailedError(
                f"The curator exited with {process.returncode}.",
                {"stderr": tail[-ERROR_TAIL_LENGTH:]},
            )
