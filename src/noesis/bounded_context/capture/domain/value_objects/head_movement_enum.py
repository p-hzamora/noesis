"""How a worktree HEAD moved relative to the HEAD the session last saw."""

from enum import StrEnum
from typing import Self


class HeadMovementEnum(StrEnum):
    """The four ways HEAD can relate to the baseline."""

    UNCHANGED = "unchanged"
    ADVANCED = "advanced"
    BEHIND = "behind"
    DIVERGED = "diverged"

    @classmethod
    def of(cls, *, ahead: bool, behind: bool) -> Self:
        """Classify from two ancestry facts.

        Args:
            ahead: The baseline is an ancestor of HEAD (HEAD descends from it).
            behind: HEAD is an ancestor of the baseline (for instance after `reset --hard`).

        Both true means the same commit; neither true means history was rewritten (rebase, amend,
        force-push) or HEAD moved to an unrelated line.
        """
        if ahead and behind:
            return cls.UNCHANGED
        if ahead:
            return cls.ADVANCED
        if behind:
            return cls.BEHIND
        return cls.DIVERGED
