"""Journal entries across every session."""

from noesis.shared_kernel.application.dtos import BaseDto

from .capture_run_dto import CaptureRunDto


class RecentCaptureRunDto(CaptureRunDto):
    """One journaled event, with the session it belongs to spelled out.

    Attributes:
        repo_id: The repository part of the session id (`<name>-<digest>`); empty when the id
            was not derived inside a repository.
        session_label: Short session label (the digest of a derived id, else its first characters).
    """

    repo_id: str = ""
    session_label: str = ""


class RecentCaptureRunListDto(BaseDto):
    """The most recent journal entries of all sessions, newest first.

    Attributes:
        runs: The entries.
    """

    runs: tuple[RecentCaptureRunDto, ...]
