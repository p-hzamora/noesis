"""Reads the PEP 610 `direct_url.json` of the distribution a package folder belongs to."""

import json
import re
from importlib.metadata import Distribution, distributions
from pathlib import Path

from noesis.diagnostics.application.enums import InstallSourceEnum
from noesis.diagnostics.application.ports.updates import CheckoutSnapshot

DISTRIBUTION_NAME: str = "noesis"
DIRECT_URL_FILE: str = "direct_url.json"
_EXTRA_MARKER: re.Pattern[str] = re.compile(r"""extra\s*==\s*['"]([^'"]+)['"]""")
_REQUIREMENT_NAME: re.Pattern[str] = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def read_install_record(
    package_dir: Path, distribution_name: str = DISTRIBUTION_NAME
) -> CheckoutSnapshot:
    """What the install record next to `package_dir` says; never raises.

    The record is the `<name>-<version>.dist-info` beside the package folder (the
    `site-packages` it was installed into), so the package checked is the one the record
    describes. For a git install the snapshot carries the URL, the installed commit and the
    requested branch or tag, plus the extras whose requirements are all installed beside it;
    `remote_sha` is left for the caller to read from the network.
    """
    try:
        installed: dict[str, Distribution] = {
            _normalized(dist.metadata["Name"] or ""): dist
            for dist in distributions(path=[str(package_dir.parent)])
        }
        found: Distribution | None = installed.get(_normalized(distribution_name))
        if found is None:
            return CheckoutSnapshot(install_source=InstallSourceEnum.UNRECORDED)
        text: str | None = found.read_text(DIRECT_URL_FILE)
        if text is None:
            return CheckoutSnapshot(install_source=InstallSourceEnum.INDEX)
        return _from_direct_url(json.loads(text)).model_copy(
            update={"installed_extras": _installed_extras(found, set(installed))}
        )
    except Exception:  # an unreadable record is "unrecorded", never an error
        return CheckoutSnapshot(install_source=InstallSourceEnum.UNRECORDED)


def _from_direct_url(record: object) -> CheckoutSnapshot:
    """The snapshot a parsed `direct_url.json` describes (PEP 610)."""
    if not isinstance(record, dict):
        return CheckoutSnapshot(install_source=InstallSourceEnum.UNRECORDED)
    url: str | None = _text(record.get("url"))
    vcs_info: object = record.get("vcs_info")
    if isinstance(vcs_info, dict):
        if vcs_info.get("vcs") != "git":
            return CheckoutSnapshot(install_source=InstallSourceEnum.OTHER_VCS, remote_url=url)
        return CheckoutSnapshot(
            install_source=InstallSourceEnum.GIT,
            remote_url=url,
            local_sha=_text(vcs_info.get("commit_id")),
            remote_branch=_text(vcs_info.get("requested_revision")),
        )
    if "dir_info" in record:
        return CheckoutSnapshot(install_source=InstallSourceEnum.LOCAL_FOLDER, remote_url=url)
    if "archive_info" in record:
        return CheckoutSnapshot(install_source=InstallSourceEnum.ARCHIVE, remote_url=url)
    return CheckoutSnapshot(install_source=InstallSourceEnum.UNRECORDED, remote_url=url)


def _installed_extras(dist: Distribution, installed: set[str]) -> tuple[str, ...]:
    """The extras of `dist` whose every requirement is installed (install.sh records none).

    An extra counts only when it adds at least one requirement and all of them are present.
    """
    needs: dict[str, set[str]] = {}
    for requirement in dist.requires or ():
        marker: re.Match[str] | None = _EXTRA_MARKER.search(requirement)
        name: re.Match[str] | None = _REQUIREMENT_NAME.match(requirement)
        if marker and name:
            needs.setdefault(marker.group(1), set()).add(_normalized(name.group(0)))
    return tuple(sorted(extra for extra, names in needs.items() if names <= installed))


def _normalized(name: str) -> str:
    """PEP 503 name normalization."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None
