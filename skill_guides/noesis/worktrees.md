---
title: Worktrees
load_when: Capturing in a linked git worktree, or `capture runs` shows `ambiguous_worktree`
---

# Worktrees

Every worktree of a repository is one repository: commits made in a linked worktree are
captured (even when the hook reports the main checkout as the working directory), the brief
records the branch the commit was made on, and the records go to the main repository's project,
`<main repo folder name>`. If two worktrees committed within two minutes and the command
does not say which one, noesis records neither and `capture runs` shows `ambiguous_worktree`:
tell the user, and have them commit again.
