"""Decides how a checkout, or an install from a git URL, compares with its origin."""

import re

from noesis.diagnostics.application.enums import InstallSourceEnum, UpdateVerdictEnum
from noesis.diagnostics.application.ports.updates import CheckoutSnapshot

from .update_assessment import UpdateAssessment


def _unknown(reason: str) -> UpdateAssessment:
    return UpdateAssessment(verdict=UpdateVerdictEnum.UNKNOWN, reason=reason)


_MIN_SHA_PREFIX: int = 7
_NOT_COMPARABLE: dict[InstallSourceEnum, str] = {
    InstallSourceEnum.OTHER_VCS: "installed from a version control system other than git",
    InstallSourceEnum.LOCAL_FOLDER: "installed from a local folder",
    InstallSourceEnum.ARCHIVE: "installed from an archive or wheel URL",
    InstallSourceEnum.INDEX: "installed from a package index",
    InstallSourceEnum.UNRECORDED: "no install record next to the package",
}


def _is_commit(revision: str, sha: str) -> bool:
    """Whether the requested revision is the installed commit itself (a pinned install)."""
    return (
        len(revision) >= _MIN_SHA_PREFIX
        and re.fullmatch(r"[0-9a-f]+", revision) is not None
        and sha.startswith(revision)
    )


def _assess_install(snapshot: CheckoutSnapshot) -> UpdateAssessment:
    """The verdict for a package that is not in a checkout, from its install record."""
    source: InstallSourceEnum | None = snapshot.install_source
    if source is None:
        return _unknown("noesis was not installed from a git checkout (not a git checkout)")
    if source is not InstallSourceEnum.GIT:
        where: str = f" ({snapshot.remote_url})" if snapshot.remote_url else ""
        return _unknown(
            f"not a git checkout and not installed from a git URL: {_NOT_COMPARABLE[source]}{where}"
        )
    if snapshot.remote_url is None or snapshot.local_sha is None:
        return _unknown("the git install record names no URL or no commit")
    revision: str | None = snapshot.remote_branch
    if revision is not None and _is_commit(revision, snapshot.local_sha):
        return _unknown(f"installed at a pinned commit ({revision}); there is no branch to follow")
    target: str = f"`{revision}`" if revision else "default branch"
    if snapshot.remote_sha is None:
        return _unknown(
            f"could not read origin's {target} at {snapshot.remote_url} "
            "(unreachable, timed out, or no such branch or tag)"
        )
    if snapshot.remote_sha == snapshot.local_sha:
        return UpdateAssessment(
            verdict=UpdateVerdictEnum.UP_TO_DATE,
            reason=f"the installed commit matches origin's {target}",
        )
    return UpdateAssessment(
        verdict=UpdateVerdictEnum.BEHIND,
        reason=(
            f"origin's {target} points to another commit than the installed one (taken as "
            "newer: histories are not compared for an install from a git URL)"
        ),
    )


def assess_update(snapshot: CheckoutSnapshot) -> UpdateAssessment:
    """The verdict for `snapshot`; any missing fact makes it `unknown` with a named reason.

    Outside a checkout the install record decides: an install from a git URL is `up_to_date`
    when its commit is the one its branch or tag points to, else `behind`.
    """
    if snapshot.checkout is None:
        return _assess_install(snapshot)
    if snapshot.remote_url is None:
        return _unknown("the checkout has no `origin` remote")
    if snapshot.local_sha is None:
        return _unknown("could not read the local commit")
    if snapshot.remote_sha is None:
        return _unknown("could not read origin's latest commit (unreachable or timed out)")
    if snapshot.remote_sha == snapshot.local_sha:
        return UpdateAssessment(
            verdict=UpdateVerdictEnum.UP_TO_DATE, reason="the checkout matches origin"
        )
    if snapshot.remote_contains_local is None or snapshot.local_contains_remote is None:
        return _unknown("cannot compare histories (origin's commit could not be fetched)")
    if snapshot.local_contains_remote:
        return UpdateAssessment(
            verdict=UpdateVerdictEnum.AHEAD, reason="the checkout has commits origin does not"
        )
    if snapshot.remote_contains_local:
        return UpdateAssessment(
            verdict=UpdateVerdictEnum.BEHIND, reason="origin has commits the checkout lacks"
        )
    return UpdateAssessment(
        verdict=UpdateVerdictEnum.DIVERGED,
        reason="the checkout and origin each have commits the other lacks",
    )
