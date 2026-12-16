"""RecordReconciler: banding, the same-type rule, injected thresholds, the in-run guard, lookup availability.

Scores come from text overlap with the stored record; the finder only names ids, so the texts of
`tests.support.auto_approve_fakes` decide the band.
"""

from typing import Any

import pytest
from tests.support.auto_approve_fakes import (
    BASE,
    CLEAN_1,
    RECONCILER,
    RELATED,
    ScriptedFinder,
    load,
    make_world,
    store_hits,
)

from noesis.bounded_context.knowledge.domain.value_objects import RecordId, RecordStatusEnum

pytestmark = pytest.mark.unit


async def reconcile(
    world: Any, text: tuple[str, str], *, reconciler: Any = None, **extra: Any
) -> Any:
    """`reconcile` for a knowledge candidate with `text` in the default space."""
    return await (reconciler or world.reconciler()).reconcile(
        title=text[0],
        body=text[1],
        record_type="knowledge",
        space_id=world.env.space_id,
        project_key="acme",
        **extra,
    )


async def test_identical_text_of_an_accepted_record_is_a_duplicate() -> None:
    """Kind: new"""
    world = await make_world()
    base = await world.seed("base", BASE, status=RecordStatusEnum.ACCEPTED)

    outcome = await reconcile(world, BASE)

    assert [d.id for d in outcome.reconciliation.duplicates] == [base.value]
    assert outcome.reconciliation.duplicates[0].score == 1.0
    assert outcome.reconciliation.related == ()
    assert outcome.lookup_available is True


async def test_partly_alike_text_is_related_not_duplicate() -> None:
    """Kind: new"""
    world = await make_world()
    base = await world.seed("base", BASE, status=RecordStatusEnum.ACCEPTED)

    outcome = await reconcile(world, RELATED)

    assert outcome.reconciliation.duplicates == ()
    assert [r.id for r in outcome.reconciliation.related] == [base.value]
    assert 0.3 <= outcome.reconciliation.related[0].score < 0.8


async def test_unrelated_text_is_neither() -> None:
    """Kind: new"""
    world = await make_world()
    await world.seed("base", BASE, status=RecordStatusEnum.ACCEPTED)

    outcome = await reconcile(world, CLEAN_1)

    assert outcome.reconciliation.duplicates == () and outcome.reconciliation.related == ()


@pytest.mark.parametrize(
    ("hit_type", "is_duplicate"),
    [("knowledge", True), ("experience", False)],
    ids=["same-type-control", "different-type"],
)
async def test_a_hit_of_another_record_type_is_never_a_duplicate(
    hit_type: str, is_duplicate: bool
) -> None:
    """Kind: new. Same stored text, same score; only the hit's record type differs (the remember rule)."""
    world = await make_world()
    base = await world.seed("base", BASE, status=RecordStatusEnum.ACCEPTED)
    finder = ScriptedFinder([(base.value, hit_type, "authoritative")])

    outcome = await reconcile(world, BASE, reconciler=world.reconciler(finder=finder))

    assert bool(outcome.reconciliation.duplicates) is is_duplicate
    if not is_duplicate:
        assert [r.id for r in outcome.reconciliation.related] == [base.value]


@pytest.mark.parametrize(
    ("kwargs", "text", "duplicates", "related"),
    [
        pytest.param({"related_threshold": 0.99}, RELATED, 0, 0, id="related-threshold-raised"),
        pytest.param(
            {"duplicate_threshold": 0.05, "related_threshold": 0.01},
            RELATED,
            1,
            0,
            id="duplicate-threshold-lowered",
        ),
        pytest.param({"duplicate_threshold": 0.99}, BASE, 1, 0, id="identical-still-duplicate"),
    ],
)
async def test_injected_thresholds_move_the_bands(
    kwargs: dict[str, float], text: tuple[str, str], duplicates: int, related: int
) -> None:
    """Kind: new"""
    world = await make_world()
    await world.seed("base", BASE, status=RecordStatusEnum.ACCEPTED)

    outcome = await reconcile(world, text, reconciler=world.reconciler(**kwargs))

    assert (len(outcome.reconciliation.duplicates), len(outcome.reconciliation.related)) == (
        duplicates,
        related,
    )


async def test_a_record_accepted_earlier_in_the_run_counts_as_authoritative() -> None:
    """Kind: new. The in-run guard: no store hit, but `also_authoritative` carries the text."""
    world = await make_world()
    earlier = RecordId(value="0" * 25 + "5")
    accepted = load(RECONCILER, "AcceptedInRun")(record_id=earlier, text=f"{BASE[0]} {BASE[1]}")
    world.finder = ScriptedFinder(())

    outcome = await reconcile(world, BASE, also_authoritative=(accepted,))

    assert [d.id for d in outcome.reconciliation.duplicates] == [earlier.value]


async def test_an_unrelated_record_accepted_earlier_does_not_match() -> None:
    """Kind: new"""
    world = await make_world()
    accepted = load(RECONCILER, "AcceptedInRun")(
        record_id=RecordId(value="0" * 25 + "5"), text=f"{CLEAN_1[0]} {CLEAN_1[1]}"
    )

    outcome = await reconcile(
        world,
        BASE,
        reconciler=world.reconciler(finder=ScriptedFinder(())),
        also_authoritative=(accepted,),
    )

    assert outcome.reconciliation.duplicates == () and outcome.reconciliation.related == ()


async def test_the_in_run_guard_uses_the_same_thresholds() -> None:
    """Kind: new"""
    world = await make_world()
    accepted = load(RECONCILER, "AcceptedInRun")(
        record_id=RecordId(value="0" * 25 + "5"), text=f"{BASE[0]} {BASE[1]}"
    )
    reconciler = world.reconciler(
        finder=ScriptedFinder(()), duplicate_threshold=0.05, related_threshold=0.01
    )

    outcome = await reconcile(world, RELATED, reconciler=reconciler, also_authoritative=(accepted,))

    assert len(outcome.reconciliation.duplicates) == 1


@pytest.mark.parametrize(
    ("finder", "available"),
    [
        pytest.param(ScriptedFinder(fail=True), False, id="finder-error"),
        pytest.param(
            ScriptedFinder(semantic_state="unavailable"), False, id="semantic-unavailable"
        ),
        pytest.param(ScriptedFinder(semantic_state="absent"), True, id="semantic-absent-is-fine"),
        pytest.param(ScriptedFinder(semantic_state="ready"), True, id="semantic-ready"),
    ],
)
async def test_lookup_availability_fails_closed_on_error_or_unavailable_only(
    finder: ScriptedFinder, available: bool
) -> None:
    """Kind: new"""
    world = await make_world()

    outcome = await reconcile(world, BASE, reconciler=world.reconciler(finder=finder))

    assert outcome.lookup_available is available
    if finder.fail or finder.semantic_state == "unavailable":
        assert outcome.reconciliation.warnings  # remember keeps its warning text


async def test_store_hits_include_the_record_being_judged_without_reporting_it_as_authoritative() -> (
    None
):
    """Kind: new. The finder also returns the proposed candidate; it is reported with a non-authoritative label."""
    world = await make_world()
    candidate = await world.seed("only", BASE)
    assert store_hits(world.env.store)() == [(candidate.value, "knowledge", "proposed")]

    outcome = await reconcile(world, BASE)

    assert {d.authority for d in outcome.reconciliation.duplicates} <= {"proposed"}
