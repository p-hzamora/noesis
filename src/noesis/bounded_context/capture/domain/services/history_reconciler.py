"""Pure rule that maps pending commits onto rewritten history."""

from collections.abc import Collection, Mapping

from noesis.bounded_context.capture.domain.value_objects import CommitRecord, Resolution


class HistoryReconciler:
    """Decides what happens to each pending commit once history may have been rewritten.

    A pending commit that is still reachable stays. One that is not reachable is replaced by its
    rewritten twin (same patch id) when there is one, and otherwise superseded. No I/O.
    """

    def resolve(
        self,
        pending: tuple[CommitRecord, ...],
        reachable: Collection[str],
        rewritten_by_patch_id: Mapping[str, CommitRecord],
    ) -> Resolution:
        """Resolve every pending commit, keeping the order (oldest first).

        Args:
            pending: The pending commits.
            reachable: Shas of `pending` that are still reachable.
            rewritten_by_patch_id: Commits of the rewritten side, by patch id.

        Returns:
            The resulting pending list and what was replaced or superseded. A twin keeps the old
            record's stat lines when it has none, and its worktree and branch labels.
        """
        kept: list[CommitRecord] = []
        replaced: dict[str, str] = {}
        superseded: list[str] = []
        for commit in pending:
            if commit.sha in reachable:
                kept.append(commit)
                continue
            twin: CommitRecord | None = (
                rewritten_by_patch_id.get(commit.patch_id) if commit.patch_id else None
            )
            if twin is None or twin.sha == commit.sha:
                superseded.append(commit.sha)
                continue
            replaced[commit.sha] = twin.sha
            if all(existing.sha != twin.sha for existing in kept):
                kept.append(
                    twin.model_copy(
                        update={
                            "stat_lines": twin.stat_lines or commit.stat_lines,
                            "worktree": twin.worktree or commit.worktree,
                            "branch": twin.branch or commit.branch,
                        }
                    )
                )
        return Resolution(kept=tuple(kept), replaced=replaced, superseded=tuple(superseded))
