# ADR-0010: more than one coding agent

Status: accepted, 2026-12-10.

## Context

Capture and curation were tied to Claude Code in three places: the hooks were registered only in
Claude Code's settings, the transcript reader parsed only Claude Code's JSONL, and the curator
shelled out to `claude -p`. A user of another agent could not capture anything.

## Decision

**The curator is built by a factory.** `NOESIS_CURATOR_AGENT` (`claude` by default, or `codex`)
selects an entry of one table in the composition root (`interfaces/cli/bootstrap/curator_factory.py`).
An entry says how to build the `ICurator` adapter and which executable it needs. A new curator is
one adapter, one enum value and one entry; nothing else changes.

**Each agent has its own hook command.** `noesis hook claude-code` and `noesis hook codex` share
the payload and routing (the two agents send the same fields) and differ in the transcript
reader. `noesis integrate <agent>` writes the agent's own hook file.

**Codex registers `Stop` and `SessionEnd` only, both synchronous.** Codex has no `if` filter, so a
`PostToolUse` hook would start noesis after every command. State-based capture (ADR-0009) finds
commits at `Stop`, so nothing is lost.

**The curator agent is independent of the captured agent.** Work done in Codex can be curated by
Claude and the reverse.

## Consequences

- Codex runs a new hook only after the user trusts it (`/hooks` inside Codex).
- The Codex curator has no spend cap; `NOESIS_CURATOR_MAX_BUDGET_USD` applies to Claude only.
- The Codex rollout format is not a public contract; the reader is tolerant and covered by tests.
- The task briefing of `noesis search` still runs the `claude` CLI. It is a follow-up.

## Alternatives considered

- **One hook command that guesses the agent** from the payload: fragile, the payloads match.
- **Picking the curator from the captured agent**: it hides the choice, and the curator also runs
  for `curate` and `import`, where there is no captured agent.
