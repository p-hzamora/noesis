# `noesis capture`

Inspect what capture did and switch it on or off for an agent session. Capture is on by default
once the Claude Code hooks are installed: the first hook of a session inside a git repository
starts a live session when it records commits (`capture.auto_enable`, env
`NOESIS_CAPTURE_AUTO_ENABLE`, default true), so `capture on` is optional. At each Stop and
SessionEnd hook noesis compares the worktree HEADs with the session's baseline and records every
new commit (first parent, no merges, newest 50), whatever tool made it. A history rewrite (amend,
rebase, reset, force-push) shows in `capture runs` as `history_rewritten`
([ADR-0009](../adr/0009-state-based-capture.md)). Flow:
[capture](../workflows/capture.md), [pipeline](../workflows/capture-pipeline.md).

All four commands take `--session <id>`: the agent session id (in Claude Code skills
`${CLAUDE_SESSION_ID}`). Omit it when the harness exposes its own (`NOESIS_SESSION_ID`, Codex);
`capture on` then prints the id to pass back.

`capture runs` also works with no session at all: when neither `--session` nor an ambient id
is there, it lists the most recent journal entries of every session, newest first, from any
folder (inside a repository or not). Each row shows the time, the repository (the repo part of
the session id; `-` for ids derived elsewhere), the short session label, the outcome and the
detail. `--json` returns `{"scope": "all", "runs": [...]}`, each run with `session_id`,
`repo_id` and `session_label`. `--children` needs a session and is ignored (with a warning)
without one. An empty journal prints `no capture runs journaled yet in any session` and exits 0.
It only reads: nothing is written.

| Command | Does | Options |
|---|---|---|
| `capture on` | Optional: choose `--mode dry-run`, start a `--parent` sub-agent session, or force a session on. A repeat call keeps pending work and changes nothing. | `--parent <session>` (sub-agent: own state, inherits the parent's mode, shown by `runs --children`); `--mode live\|dry-run` (live curates into the knowledge store as proposed records, dry-run only stores briefs; default keeps the session's mode, live for a new one) |
| `capture off` | Keep capture off for the session (auto-start respects it; on a session never created it saves a disabled one). Pending work is kept. | |
| `capture status` | Show whether capture is on and what is pending. | |
| `capture runs` | Show the session journal: marks, hand-overs, skips and curation results. Without any session id: the newest entries of all sessions, newest first. | `--limit <1-1000>` most recent entries (default 50); `--children` also the sub-agent sessions (needs a session) |
