"""The update verdict, from what was observed about the checkout."""

from pathlib import Path

import pytest

from noesis.diagnostics.application.enums import InstallSourceEnum, UpdateVerdictEnum
from noesis.diagnostics.application.policies import UpdateAssessment, assess_update
from noesis.diagnostics.application.ports.updates import CheckoutSnapshot

pytestmark = pytest.mark.unit

LOCAL = "a" * 40
REMOTE = "b" * 40


def _snapshot(**changes: object) -> CheckoutSnapshot:
    values: dict[str, object] = {
        "checkout": Path("/src/noesis"),
        "branch": "main",
        "remote_url": "git@example.com:o/noesis.git",
        "local_sha": LOCAL,
        "remote_branch": "main",
        "remote_sha": REMOTE,
        "remote_contains_local": True,
        "local_contains_remote": False,
    } | changes
    return CheckoutSnapshot.model_validate(values)


@pytest.mark.parametrize(
    ("changes", "verdict"),
    [
        ({"remote_sha": LOCAL, "remote_contains_local": None, "local_contains_remote": None},
         UpdateVerdictEnum.UP_TO_DATE),
        ({"remote_contains_local": True, "local_contains_remote": False}, UpdateVerdictEnum.BEHIND),
        ({"remote_contains_local": False, "local_contains_remote": True}, UpdateVerdictEnum.AHEAD),
        ({"remote_contains_local": False, "local_contains_remote": False},
         UpdateVerdictEnum.DIVERGED),
    ],
)  # fmt: skip
def test_histories_decide_the_verdict(
    changes: dict[str, object], verdict: UpdateVerdictEnum
) -> None:
    assert assess_update(_snapshot(**changes)).verdict is verdict


@pytest.mark.parametrize(
    ("changes", "reason_part"),
    [
        ({"checkout": None}, "not a git checkout"),
        ({"remote_url": None}, "no `origin` remote"),
        ({"remote_sha": None}, "could not read"),
        ({"local_sha": None}, "local commit"),
        ({"remote_contains_local": None}, "cannot compare histories"),
        ({"local_contains_remote": None}, "cannot compare histories"),
    ],
)
def test_missing_facts_are_unknown_with_a_named_reason(
    changes: dict[str, object], reason_part: str
) -> None:
    assessment: UpdateAssessment = assess_update(_snapshot(**changes))

    assert assessment.verdict is UpdateVerdictEnum.UNKNOWN
    assert reason_part in assessment.reason


def test_a_dirty_tree_does_not_change_the_verdict() -> None:
    assert assess_update(_snapshot(dirty=True)).verdict is UpdateVerdictEnum.BEHIND


def _install(**changes: object) -> CheckoutSnapshot:
    values: dict[str, object] = {
        "install_source": InstallSourceEnum.GIT,
        "remote_url": "https://example.com/o/noesis",
        "local_sha": LOCAL,
        "remote_branch": "main",
        "remote_sha": LOCAL,
    } | changes
    return CheckoutSnapshot.model_validate(values)


def test_a_git_install_at_its_branch_commit_is_up_to_date() -> None:
    assessment: UpdateAssessment = assess_update(_install())

    assert assessment.verdict is UpdateVerdictEnum.UP_TO_DATE
    assert "`main`" in assessment.reason


def test_a_git_install_whose_branch_moved_is_behind() -> None:
    assessment: UpdateAssessment = assess_update(_install(remote_sha=REMOTE))

    assert assessment.verdict is UpdateVerdictEnum.BEHIND
    assert "histories are not compared" in assessment.reason


def test_a_git_install_without_a_requested_revision_names_the_default_branch() -> None:
    assert "default branch" in assess_update(_install(remote_branch=None)).reason


@pytest.mark.parametrize(
    ("changes", "reason_part"),
    [
        ({"remote_sha": None}, "could not read origin's `main`"),
        ({"remote_url": None}, "no URL or no commit"),
        ({"local_sha": None}, "no URL or no commit"),
        ({"remote_branch": LOCAL[:12], "remote_sha": None}, "pinned commit"),
        ({"remote_branch": LOCAL, "remote_sha": REMOTE}, "pinned commit"),
        ({"install_source": InstallSourceEnum.LOCAL_FOLDER, "remote_url": "file:///src/noesis"},
         "local folder (file:///src/noesis)"),
        ({"install_source": InstallSourceEnum.ARCHIVE}, "archive or wheel"),
        ({"install_source": InstallSourceEnum.OTHER_VCS}, "other than git"),
        ({"install_source": InstallSourceEnum.INDEX}, "package index"),
        ({"install_source": InstallSourceEnum.UNRECORDED}, "no install record"),
        ({"install_source": None}, "not a git checkout"),
    ],
)  # fmt: skip
def test_an_install_that_cannot_be_compared_is_unknown_with_a_named_reason(
    changes: dict[str, object], reason_part: str
) -> None:
    assessment: UpdateAssessment = assess_update(_install(**changes))

    assert assessment.verdict is UpdateVerdictEnum.UNKNOWN
    assert reason_part in assessment.reason


def test_a_checkout_ignores_the_install_source() -> None:
    snapshot: CheckoutSnapshot = _snapshot(install_source=InstallSourceEnum.GIT, remote_sha=LOCAL)

    assert assess_update(snapshot).verdict is UpdateVerdictEnum.UP_TO_DATE
