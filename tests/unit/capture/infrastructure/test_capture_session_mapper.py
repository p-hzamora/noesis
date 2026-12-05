"""The stored session document keeps loading across additive changes."""

from noesis.bounded_context.capture.domain.value_objects import CommitRecord, DiffSize
from noesis.bounded_context.capture.infrastructure.outbound.persistence.mappers.capture_session_mapper import (
    CaptureSessionMapper,
)
from noesis.shared_kernel.domain import JsonObject

_OLD_DOCUMENT: JsonObject = {
    "version": 2,
    "session_id": "abcd1234ef",
    "enabled": True,
    "mode": "live",
    "repository_path": "/work/demo",
    "pending": [
        {
            "sha": "a" * 40,
            "subject": "feat: old",
            "size": {"files": 1, "lines": 3},
            "branch": "main",
        }
    ],
    "cursor": {"offset": 0},
    "failed_handovers": 0,
    "created_at": "2026-10-30T12:00:00Z",
    "updated_at": "2026-10-30T12:00:00Z",
}


def test_a_document_stored_before_patch_id_and_stat_lines_still_loads_with_defaults() -> None:
    session = CaptureSessionMapper().to_entity(_OLD_DOCUMENT)

    (record,) = session.pending
    assert (record.sha, record.patch_id, record.stat_lines) == ("a" * 40, None, ())


def test_patch_id_and_stat_lines_round_trip() -> None:
    mapper = CaptureSessionMapper()
    session = mapper.to_entity(_OLD_DOCUMENT)
    record = CommitRecord(
        sha="b" * 40,
        subject="feat: new",
        size=DiffSize(files=1, lines=2),
        patch_id="c" * 40,
        stat_lines=("a.py | 2 ++", "1 file changed"),
    )
    object.__setattr__(session, "pending", (record,))

    (reloaded,) = mapper.to_entity(mapper.to_document(session)).pending

    assert reloaded == record
