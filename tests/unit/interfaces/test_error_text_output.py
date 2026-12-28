"""Text rendering of an error whose metadata lists records (stderr, no --json)."""

import pytest

from noesis.exceptions import ReviewAcceptIncompleteError
from noesis.interfaces.cli import output

pytestmark = pytest.mark.unit


def test_each_listed_record_is_one_readable_line(capsys: pytest.CaptureFixture[str]) -> None:
    error = ReviewAcceptIncompleteError(
        "1 of 2 record(s) failed; 1 accepted.",
        {
            "applied": True,
            "counts": {"requested": 2, "accepted": 1, "failed": 1},
            "items": [
                {"id": "A", "outcome": "accepted", "status": "accepted", "replayed": False},
                {
                    "id": "B",
                    "outcome": "failed",
                    "code": "KNOWLEDGE_202_REVISION_CONFLICT",
                    "message": "stale",
                    "next_steps": ["Run record get."],
                },
            ],
        },
        next_steps=["Fix B."],
    )

    output.emit_error(error)

    lines = capsys.readouterr().err.splitlines()
    assert lines[0].startswith("error [KNOWLEDGE_297_REVIEW_ACCEPT_INCOMPLETE]")
    assert "  counts: requested=2 accepted=1 failed=1" in lines
    assert "  items: id=A outcome=accepted status=accepted replayed=False" in lines
    failed = next(line for line in lines if "id=B" in line)
    assert "code=KNOWLEDGE_202_REVISION_CONFLICT" in failed and "message=stale" in failed
    assert "  next: Fix B." in lines
