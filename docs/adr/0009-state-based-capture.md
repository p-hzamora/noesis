# ADR-0009: state-based capture

Status: accepted, 2026-12-05.

## Context

Capture used to start only after the user ran `noesis capture on` in a session, and the
PostToolUse hook triggered on commands matching `git commit*`. Both are fragile. Sessions that
never ran `capture on` captured nothing, even with the hooks installed. A commit made through
another tool (a commit helper, an IDE, a script) never matched the command string, so it was
missed. A commit sha was also treated as the identity of the work, but amend, rebase,
`reset --hard` and force-push change or drop shas, which left pending commits that no longer
existed.

## Decision

**Installing the hooks is the opt-in.** Capture is on by default: `capture.auto_enable`
(env `NOESIS_CAPTURE_AUTO_ENABLE`, default `true`) creates a live session on the first hook of a
session inside a git repository. Outside a repository nothing happens. `noesis capture off` keeps
a session off. `noesis capture on` stays for `--mode dry-run`, `--parent` sub-agents and forcing a
session on.

**Triggers come from repository state, never from tool names.** At each Stop and SessionEnd hook,
noesis compares the worktree HEADs with the session's observed baseline and records every commit
in `baseline..HEAD`, whatever tool created it. The PostToolUse `git commit*` hook stays only as
an optional fast path. noesis never references a specific commit tool.

**A commit sha is provenance, not a key.** At record time noesis captures the subject, stat lines,
patch-id (`git patch-id --stable`), branch and repo, so the memory is self-contained. History
rewrites are reconciled before recording: pending commits that are no longer reachable are
dropped, rewritten commits are mapped by patch-id, and a HEAD behind the baseline resets the
baseline and records nothing. A journal outcome shows this in `noesis capture runs`. Knowledge
provenance resolves lazily as `reachable | rewritten | gone` (or is a documented follow-up).

## Consequences

- No per-session step: users who installed the hooks get capture everywhere inside git repos.
- Commits from any tool are captured; no tool list to maintain.
- Memories survive history rewrites without dangling shas.
- Cost: each hand-over runs one `claude -p` curator call. Set `capture.auto_enable` to `false`
  to opt out globally.
- The skill stub and guides no longer tell agents to run `capture on` first.

## Alternatives considered

- **Command-string matching** (`git commit*` and similar): misses every other commit path and
  couples noesis to tool names. Kept only as a fast path.
- **Per-session opt-in** (`capture on` each session): users forget it, so work is silently lost.
- **Transcript-driven capture** (decide from the conversation delta): noisy, and no durable
  anchor for what was finished; the repository state is the reliable signal.

## Later work

- Transcript-delta-driven decision capture (a piece of decision each turn).
- A per-repo opt-out list.
- Squash-merge remote shas.
