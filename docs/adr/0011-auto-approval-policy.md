# ADR-0011: auto-approval policy

Status: accepted, 2026-12-16.

## Context

`remember`, capture and curation write Knowledge as `proposed`. A person had to promote each
record with `review accept` (or the bulk accept for migrated records), so the store depended on
review time. The goal: noesis decides which proposed records to store, and notices when a record
modifies one it already holds, without a person per record.

## Decision

**An explicit command, not a hook.** `noesis review auto-approve` runs when someone or something
calls it. Records still start `proposed`; a schedule or end-of-day trigger can call the command
later.

**Preview by default.** Without `--yes` nothing is written, like every `review` command.
`--dry-run` is an explicit alias; `--dry-run --yes` is a usage error.

**A deterministic policy in the domain** (`AutoApprovalPolicy.judge`, pure, no I/O). Verdicts:
`accept` (reason `clean`), `skip` (left for a person) and `revise`. A record is skipped when it
is space-wide or multi-project, tagged `origin:migrated`, has no source or empty content, has a
subtype outside `decision|gotcha|convention|howto`, is touched by a `contradicts` assertion,
resembles an authoritative record at 0.80 or more (`duplicate`), or when the similarity lookup
failed (`lookup_unavailable`, fail closed). A record at 0.30 to 0.80 against an authoritative one
is `revise`: reported with `existing_id` and `score`, never accepted as a new record. Thresholds
are those of `remember`, in one `RecordReconciler` service used by both handlers.

**v1 does not merge.** `revise` writes nothing; the person or agent follows
`noesis consolidation propose` or `noesis assertion propose --predicate supersedes`.

**Audited and reversible.** Each accept is one transaction through `Knowledge.accept`, with the
agent actor `auto-approve`, basis `auto_approval` (new `DecisionBasisEnum` value, no schema
change) and the reason `auto-approve: clean (invoked by <kind> <name>)`. It shows in `review log`
and `review retract` undoes it. Idempotency: only `proposed` records are read, the accept pins the
judged revision, and the ledger key is `auto-approve:<record_id>:<head_revision>`.

**Authority stays cooperative.** The actor is an agent, so `ReviewAuthorityPolicy` applies: only a
record of exactly one project is accepted; space-wide records remain the user's. An invoking
`user` does not widen this.

**A second composition entry point.** `auto_approve_handlers_builder.py` builds the handler with
Retrieval's finder, because building Retrieval for every review command is wasteful and
`knowledge_handlers_builder` would import it cyclically. It shares `build_knowledge_persistence`.
Precedent: `remember_handlers_builder.py`.

## Consequences

- **Agent self-promotion.** An agent can run `--yes` and promote its own proposals, and an
  `agent_session` source alone passes the source check. This is the purpose of the command and
  weakens the human gate. Mitigations: one project at a time, `--limit` (default 50) per run,
  the full review log, `review retract`, and preview by default.
- **Semantic-index residual.** `absent` semantic state is not fail-closed (the index is opt-in);
  `unavailable` and finder errors are. A near copy that only the semantic index would find can be
  accepted, and index lag between runs has the same effect. Retract fixes it.
- Retrieval ranking depends on status only, so the new basis does not change ranking.
- `revise` is half of "know which one it modifies": noticing, not yet acting.
- The command name says "approve"; the domain says accept (`accepted`, shown as `authoritative`).

## Alternatives considered

- **Run from a hook at capture time**: removes the explicit step and the audit moment; rejected.
- **Apply by default, preview with `--dry-run`**: literal reading of the request, but unlike every
  other `review` command and unsafe by default.
- **Require a non-session source**: stricter, but most `remember` records come from agent
  sessions, which would defeat the goal.
- **Merge or supersede automatically on `revise`**: needs a judge better than word overlap;
  deferred behind the same policy port.
- **An LLM judge**: non-deterministic and costly; the policy can be replaced later without
  changing the command.
- **Extend the review queue read port**: would break its fakes; a separate read port was added.
