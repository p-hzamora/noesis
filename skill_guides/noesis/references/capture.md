# Capture: the session id and the hooks

## The session id

noesis stores the session under its own id, `<repo>-<12 hex>`, derived from the id you give it
and from the repository, so the CLI and the hooks always agree. `result.session_id` of every
capture command is that stored id; passing it back as `--session` is stable.

- Claude Code: pass `${CLAUDE_SESSION_ID}`, as in the guide's capture examples.
- Codex: leave `--session` out. noesis reads the Codex thread id (`CODEX_THREAD_ID`, then
  `CODEX_SESSION_ID`), which stays the same after `codex resume`, so every command finds the
  same session.
- Capture is on by default once the hooks are installed: the first hook of a session inside a git
  repository starts a live session (`capture.auto_enable`), so `capture on` is optional (dry-run,
  `--parent`, forcing a session on).
- A harness with no session id of its own: leave `--session` out of `capture on`. If
  `NOESIS_SESSION_ID` is exported noesis uses it; otherwise it starts a fresh session and prints
  its id in `result.session_id`. Pass that id as `--session` to `status` and `off`; without one
  they fail with `CAPTURE_202_SESSION_ID_MISSING` (exit 2).
- `capture runs` without any session id (no `--session`, nothing in the environment) does not
  fail: it lists the newest journal entries of every session, newest first, and works from any
  folder. Use it to answer "was my last commit captured?". `--json` gives
  `result.scope = "all"` and each run carries `session_id`, `repo_id` (empty for an id not
  derived in a repository) and `session_label`; `--limit` applies, `--children` is ignored with a
  warning. With `--session` or an ambient id it shows that session's journal as before.
- `result.generated` is `true` when noesis had to choose the id itself (nothing was given and
  nothing was in the environment); it also prints a `warning:` on stderr. No hook can match a
  generated id, because the hooks only know the agent's own session id: that session would stay
  idle, and the hooks would auto-start their own. Do not report success; run
  `capture on --session <the agent's session id>` instead (in Claude Code: `${CLAUDE_SESSION_ID}`). Use a generated id only on a harness that
  gives hooks nothing to match, and say so to the user.
- A blank value is never an id. `--session ""` or `--session "  "` (and a blank `--parent`)
  fails with `INTERFACE_003_BLANK_SESSION_ID` (exit 2) before anything is read or written; it is
  not replaced by the environment. A blank `NOESIS_SESSION_ID` or Codex variable counts as not
  set. Only a hook payload with a blank id reaches `CAPTURE_001_INVALID_SESSION_ID`, and hooks
  never fail the session.
- Capture commands (except `capture runs` without a session) work only inside a git repository: outside one they fail with
  `INTERFACE_002_NOT_IN_GIT_REPOSITORY` (exit 2), because the session is stored per repository.
- `capture on` is idempotent: a repeat call keeps the pending commits and the transcript
  cursor, keeps the mode unless you pass `--mode`, and changes nothing.
- A sub-agent gets its own session with `capture on --parent <PARENT_SESSION_ID> --json`. It
  keeps its own pending commits, inherits the parent's mode, and is never given the parent's
  id. `capture runs --session <PARENT_SESSION_ID> --children --json` merges its runs in; each
  run carries its `session_id`. The parent must be switched on (`CAPTURE_201_SESSION_NOT_FOUND`,
  exit 1, if not; the parent's first hook normally starts it), must not be blank, and must not be the sub-agent's own session
  (`INTERFACE_004_SELF_PARENT_SESSION`, exit 2); the harness' own id is never used as the parent.
- After upgrading from a noesis that derived ids differently, run `capture on` again in each
  session you want captured; sessions switched on by the older version are not found under the
  new ids (their old state stays where it is).

Linked worktrees of a repository count as one repository.
Details: `noesis skills get noesis --reference worktrees`.

## After capture is on

Capture is on by default, so nothing else is needed. At each Stop and SessionEnd hook noesis
compares the worktree HEADs with the session's baseline and records every commit in
`baseline..HEAD`, whatever tool made it (the `git commit*` PostToolUse hook is only a fast path).
The hooks hand finished work to the curator in the background. A commit sha is provenance, not a
key: noesis stores the subject, stat, patch-id, branch and repo, and reconciles amend, rebase,
`reset --hard` and force-push first (`capture runs` shows `history_rewritten`). A range follows
first parents, skips merges and keeps the newest 50 commits (the outcome detail says when it was
truncated); if git cannot answer, the baseline is held. `capture off` keeps a
session off (even one never created); `capture.auto_enable` (`NOESIS_CAPTURE_AUTO_ENABLE`) false disables auto-start. A change counts
when the pending commits together reach the size thresholds (`config show`, run with the
same env file; `noesis skills get noesis --reference setup`). If `capture runs` shows `handed_over` without a result yet, the curator is
still running.
