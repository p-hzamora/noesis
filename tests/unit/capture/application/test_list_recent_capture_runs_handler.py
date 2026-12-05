"""ListRecentCaptureRunsHandler: the newest journal entries of every session."""

import pytest
from tests.support.capture_support import InMemoryJournal

from noesis.bounded_context.capture.application.dtos import CaptureRunDto
from noesis.bounded_context.capture.application.handlers.queries import (
    ListRecentCaptureRunsHandler,
    ListRecentCaptureRunsQuery,
)
from noesis.bounded_context.capture.domain.services import SessionIdGenerator
from noesis.bounded_context.capture.domain.value_objects import RepoId, SessionId

pytestmark = pytest.mark.unit

GENERATOR = SessionIdGenerator()
BILLING = RepoId.derive("billing", "/work/billing/.git")
SHOP = RepoId.derive("shop", "/work/shop/.git")
FIRST = GENERATOR.derive(BILLING, "first")
SECOND = GENERATOR.derive(SHOP, "second")
LEGACY = SessionId(value="08810673-1188-4fba-b6fb-98c66e27a023")


def _at(second: int) -> str:
    return f"2026-12-05T12:00:{second:02d}+00:00"


async def _journal(entries: dict[SessionId, list[int]]) -> InMemoryJournal:
    journal = InMemoryJournal()
    for session_id, seconds in entries.items():
        for second in seconds:
            await journal.append(session_id, CaptureRunDto(at=_at(second), outcome=f"o{second}"))
    return journal


def _handler(journal: InMemoryJournal) -> ListRecentCaptureRunsHandler:
    return ListRecentCaptureRunsHandler(journal=journal, generator=GENERATOR)


async def test_entries_of_every_session_are_merged_newest_first() -> None:
    journal = await _journal({FIRST: [1, 4], SECOND: [2, 5], LEGACY: [3]})

    result = await _handler(journal).handle(ListRecentCaptureRunsQuery())

    assert [run.at for run in result.runs] == [_at(5), _at(4), _at(3), _at(2), _at(1)]
    assert [run.session_id for run in result.runs] == [
        SECOND.value,
        FIRST.value,
        LEGACY.value,
        SECOND.value,
        FIRST.value,
    ]


async def test_each_entry_names_its_repository_and_short_session_label() -> None:
    journal = await _journal({FIRST: [1], LEGACY: [2]})

    legacy, first = (await _handler(journal).handle(ListRecentCaptureRunsQuery())).runs

    assert (first.repo_id, first.session_label) == (BILLING.value, GENERATOR.label(FIRST))
    assert (legacy.repo_id, legacy.session_label) == ("", GENERATOR.label(LEGACY))


async def test_limit_keeps_only_the_newest_entries() -> None:
    journal = await _journal({FIRST: [1, 3, 5], SECOND: [2, 4, 6]})

    result = await _handler(journal).handle(ListRecentCaptureRunsQuery(limit=2))

    assert [run.at for run in result.runs] == [_at(6), _at(5)]


async def test_no_journal_at_all_is_an_empty_list() -> None:
    result = await _handler(InMemoryJournal()).handle(ListRecentCaptureRunsQuery())

    assert result.runs == ()


async def test_reading_never_writes_a_journal() -> None:
    journal = await _journal({FIRST: [1]})

    await _handler(journal).handle(ListRecentCaptureRunsQuery())

    assert list(journal.entries) == [FIRST.value]
    assert len(journal.entries[FIRST.value]) == 1
