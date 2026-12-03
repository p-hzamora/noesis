"""`skills get <guide> [topic]` over the real packaged guides, and their integrity."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from noesis.bounded_context.skills.application.handlers.queries.guide_topic import parse_topic
from noesis.interfaces.cli import run

pytestmark = pytest.mark.integration

GUIDES: Path = Path(__file__).resolve().parents[3] / "skill_guides"
KERNEL: Path = GUIDES / "noesis.md"
TOPICS: Path = GUIDES / "noesis"
KERNEL_MAX_LINES: int = 260
TOPIC_REFERENCE: re.Pattern[str] = re.compile(r"noesis skills get noesis ([a-z0-9_-]+)")


def _result(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    envelope: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert envelope["ok"] is True
    result: dict[str, Any] = envelope["result"]
    return result


def _topic_names() -> list[str]:
    return sorted(path.stem for path in TOPICS.glob("*.md"))


def test_the_kernel_lists_its_topics(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["skills", "get", "noesis", "--json"]) == 0
    guide = _result(capsys)

    assert guide["topic"] is None
    assert [topic["name"] for topic in guide["topics"]] == _topic_names()
    assert guide["topics"], "skill_guides/noesis/ ships no topic"
    assert "\n## Topics\n" in guide["content"]
    for topic in guide["topics"]:
        assert f"| `{topic['name']}` |" in guide["content"]


def test_each_topic_is_served_without_frontmatter(capsys: pytest.CaptureFixture[str]) -> None:
    names: list[str] = _topic_names()
    assert names, "skill_guides/noesis/ ships no topic"
    for name in names:
        assert run(["skills", "get", "noesis", name, "--json"]) == 0
        topic = _result(capsys)
        assert topic["topic"] == name
        assert topic["title"]
        assert not topic["content"].startswith("---")


def test_the_listing_carries_the_topics(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["skills", "list", "--json"]) == 0
    noesis = next(guide for guide in _result(capsys)["guides"] if guide["name"] == "noesis")

    assert [topic["name"] for topic in noesis["topics"]] == _topic_names()
    assert all(topic["title"] and topic["load_when"] for topic in noesis["topics"])


def test_an_unknown_topic_points_back_to_the_topics_table(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(["skills", "get", "noesis", "no-such-topic", "--json"]) == 2
    error = json.loads(capsys.readouterr().out)["error"]

    assert error["code"] == "INTEGRATION_001_SKILL_GUIDE_NOT_FOUND"
    assert error["metadata"]["available"] == _topic_names()
    assert error["next_steps"] == ["Run `noesis skills get noesis` and read its Topics table."]


def test_every_topic_file_has_valid_frontmatter() -> None:
    names: list[str] = _topic_names()
    assert names, "skill_guides/noesis/ ships no topic"
    for name in names:
        topic = parse_topic("noesis", name, (TOPICS / f"{name}.md").read_text(encoding="utf-8"))
        assert topic.title
        assert topic.load_when
        assert topic.body.strip(), f"{name}: empty body"


def test_every_topic_the_kernel_names_exists() -> None:
    referenced: set[str] = set(TOPIC_REFERENCE.findall(KERNEL.read_text(encoding="utf-8")))

    assert referenced <= set(_topic_names())


def test_the_kernel_stays_short() -> None:
    assert len(KERNEL.read_text(encoding="utf-8").splitlines()) <= KERNEL_MAX_LINES
