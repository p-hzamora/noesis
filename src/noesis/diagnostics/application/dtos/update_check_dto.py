"""Result of an update check."""

from noesis.diagnostics.application.enums import InstallSourceEnum, UpdateVerdictEnum
from noesis.shared_kernel.application.dtos import BaseDto


class UpdateCheckDto(BaseDto):
    """How the checkout, or the git install, noesis runs from compares with its origin.

    Attributes:
        verdict: The comparison result.
        reason: One sentence saying why.
        checkout: Root of the checkout, or None when there is none.
        branch: Current branch.
        remote_url: URL of `origin` (for an install, the URL it was installed from).
        remote_branch: Origin's default branch (for an install, the requested branch or tag).
        local_sha: Short (7 characters) hash of the local (or installed) commit.
        remote_sha: Short (7 characters) hash of origin's commit.
        dirty: Whether the working tree has uncommitted changes.
        install_source: Outside a checkout, where the install record says noesis came from
            (`git`, `other_vcs`, `local_folder`, `archive`, `index`, `unrecorded`); None for a
            checkout or when the package folder could not be read.
        next_steps: Commands that bring the checkout and the installed tool up to date.
    """

    verdict: UpdateVerdictEnum
    reason: str
    checkout: str | None = None
    branch: str | None = None
    remote_url: str | None = None
    remote_branch: str | None = None
    local_sha: str | None = None
    remote_sha: str | None = None
    dirty: bool = False
    install_source: InstallSourceEnum | None = None
    next_steps: tuple[str, ...] = ()
