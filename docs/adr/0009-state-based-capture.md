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
(env `NOESIS_CAPTURE_AUTO_ENABLE`, default `true`) creates a live session when the first hook of a
session inside a git repository records commits. Outside a repository nothing happens. `noesis
capture off` keeps a session off: on a session that was never created it persists a disabled
session, so auto-enable leaves it alone. `noesis capture on` stays for `--mode dry-run`, `--parent` sub-agents and forcing a
session on.

**Triggers come from repository state, never from tool names.** At each Stop and SessionEnd hook,
noesis compares the worktree HEADs with the session's observed baseline and records every commit
in `baseline..HEAD`, whatever tool created it. The step that records new commits runs in the hook
dispatcher before the flush and is what creates the auto-enabled session; the flush itself does
not auto-enable. A range follows first parents, skips merges and is capped at the 50 newest
commits; truncation is shown in the outcome detail. When git cannot answer an ancestry or range
query, the baseline is held, not advanced. The PostToolUse `git commit*` hook stays only as
an optional fast path. noesis never references a specific commit tool.

**A commit sha is provenance, not a key.** At record time noesis captures the subject, stat lines,
patch-id (`git patch-id --stable`), branch and repo, so the memory is self-contained. History
rewrites are reconciled before recording: pending commits that are no longer reachable are
dropped, rewritten commits are mapped by patch-id, and a HEAD behind the baseline resets the
baseline and records nothing. The journal shows the rewrite as a `history_rewritten` outcome in
`noesis capture runs`. `patch_id` and `branch` reach Knowledge's `CommitRef`, but they are not
stored in Neo4j yet (`ContentHash` only accepts sha256 and `Source` has no field for them), so
resolving provenance as `reachable | rewritten | gone` is a follow-up, not shipped.

## Consequences

- No per-session step: users who installed the hooks get capture everywhere inside git repos.
- Commits from any tool are captured; no tool list to maintain.
- Pending work survives history rewrites; a rewrite never leaves a dangling pending sha.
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
- Store `patch_id` and the repository path on `Source` (a new attribute plus a migration).
- A Knowledge `ICommitReachability` port, so provenance resolves lazily as
  `reachable | rewritten | gone`.
