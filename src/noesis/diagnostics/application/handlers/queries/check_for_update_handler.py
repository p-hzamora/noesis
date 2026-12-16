"""Check whether the checkout, or the git install, noesis runs from is behind its origin."""

from pathlib import Path

from noesis.diagnostics.application.dtos import UpdateCheckDto
from noesis.diagnostics.application.enums import InstallSourceEnum, UpdateVerdictEnum
from noesis.diagnostics.application.policies import UpdateAssessment, assess_update
from noesis.diagnostics.application.ports.updates import CheckoutSnapshot, ICheckoutInspector
from noesis.shared_kernel.application.handlers import IHandler
from noesis.utils import FrozenObject

SHORT_SHA_LENGTH: int = 7
INSTALLER_URL: str = "https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh"
DEFAULT_SOURCE: str = "https://github.com/p-hzamora/noesis"
DEFAULT_REF: str = "main"


class CheckForUpdateQuery(FrozenObject):
    """What to inspect.

    Attributes:
        package_dir: Folder of the installed `noesis` package.
    """

    package_dir: Path


class CheckForUpdateHandler(IHandler[CheckForUpdateQuery, UpdateCheckDto]):
    """Reads the checkout (or the install record) through the inspector and states the verdict."""

    def __init__(self, *, inspector: ICheckoutInspector) -> None:
        self._inspector: ICheckoutInspector = inspector

    async def handle(self, action: CheckForUpdateQuery) -> UpdateCheckDto:
        """The verdict, its reason and, when the installation is outdated, how to update it."""
        snapshot: CheckoutSnapshot = await self._inspector.inspect(action.package_dir)
        assessment: UpdateAssessment = assess_update(snapshot)
        return UpdateCheckDto(
            verdict=assessment.verdict,
            reason=assessment.reason,
            checkout=str(snapshot.checkout) if snapshot.checkout else None,
            branch=snapshot.branch,
            remote_url=snapshot.remote_url,
            remote_branch=snapshot.remote_branch,
            local_sha=_short(snapshot.local_sha),
            remote_sha=_short(snapshot.remote_sha),
            dirty=snapshot.dirty,
            install_source=snapshot.install_source,
            next_steps=_next_steps(assessment.verdict, snapshot),
        )


def _short(sha: str | None) -> str | None:
    return sha[:SHORT_SHA_LENGTH] if sha else None


def _next_steps(verdict: UpdateVerdictEnum, snapshot: CheckoutSnapshot) -> tuple[str, ...]:
    if verdict not in (UpdateVerdictEnum.BEHIND, UpdateVerdictEnum.DIVERGED):
        return ()
    if snapshot.checkout is not None:
        return (f"git -C {snapshot.checkout} pull", f"{snapshot.checkout}/install.sh")
    if snapshot.install_source is InstallSourceEnum.GIT:
        return (
            _installer_command(
                snapshot.remote_url, snapshot.remote_branch, snapshot.installed_extras
            ),
        )
    return ()


def _installer_command(url: str | None, revision: str | None, extras: tuple[str, ...]) -> str:
    """Rerun install.sh against the same source, revision and extras; defaults are omitted.

    install.sh does not remember extras, so leaving `NOESIS_EXTRAS` out would remove them.
    """
    settings: list[str] = []
    if url and url.removesuffix(".git") != DEFAULT_SOURCE:
        settings.append(f"NOESIS_SOURCE={url}")
    if revision and revision != DEFAULT_REF:
        settings.append(f"NOESIS_REF={revision}")
    if extras:
        settings.append(f"NOESIS_EXTRAS={','.join(extras)}")
    return " ".join(["curl", "-LsSf", INSTALLER_URL, "|", *settings, "sh"])
