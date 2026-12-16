"""How the installed noesis compares with its origin."""

from enum import StrEnum


class UpdateVerdictEnum(StrEnum):
    """UP_TO_DATE: same commit. BEHIND: origin has commits the install lacks (for an install
    from a git URL: origin's branch or tag points to another commit). AHEAD: the checkout has
    commits origin lacks. DIVERGED: both have commits the other lacks. UNKNOWN: it could not be
    told (no checkout and no git install record, no origin, origin unreachable)."""

    UP_TO_DATE = "up_to_date"
    BEHIND = "behind"
    AHEAD = "ahead"
    DIVERGED = "diverged"
    UNKNOWN = "unknown"
