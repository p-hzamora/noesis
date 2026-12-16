"""Where an installed noesis that is not a git checkout came from (PEP 610 `direct_url.json`)."""

from enum import StrEnum


class InstallSourceEnum(StrEnum):
    """GIT: a git URL (`vcs_info.vcs == "git"`), comparable with its origin. OTHER_VCS: another
    version control system. LOCAL_FOLDER: a local folder (`dir_info`, editable or not).
    ARCHIVE: an archive or wheel URL (`archive_info`). INDEX: a package index (installed, no
    `direct_url.json`). UNRECORDED: no install record could be read next to the package."""

    GIT = "git"
    OTHER_VCS = "other_vcs"
    LOCAL_FOLDER = "local_folder"
    ARCHIVE = "archive"
    INDEX = "index"
    UNRECORDED = "unrecorded"
