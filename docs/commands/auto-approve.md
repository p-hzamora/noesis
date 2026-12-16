# noesis review auto-approve

Let noesis accept the clean proposed Knowledge records itself, so the store does not wait for a
person to review each one. It is an explicit command (no hook, no schedule): records still start
`proposed`, and only this command, `review accept` or the bulk accept promote them. It needs
`NOESIS_NEO4J_PASSWORD` and the `review` schema step like the other `review` commands;
`--help` and usage errors never connect.

```text
noesis review auto-approve [--project <key>] [--limit <n>] [--cursor <c>]
                           [--dry-run | --yes] [--json]
```

## What it does

1. Reads the `proposed` Knowledge of the active space, ascending id (`--limit`, default 50).
2. Gives each record a verdict from a deterministic policy (no LLM, no network).
3. With `--yes`, accepts the `accept` ones, one record per transaction, as the agent actor
   `auto-approve` with basis `auto_approval`. Everything else stays `proposed`.

It never edits, merges, deletes or creates a record, and it does not touch Assertions.

## Options

- Without `--yes` nothing is written: the result shows what would happen (`applied: false`).
  `--dry-run` is an explicit alias of that default; the other `review` commands have no
  `--dry-run`, they preview whenever `--yes` is absent. `--dry-run` with `--yes` is a usage error
  (exit 2).
- `--project <key>`: judge this project's records. Space-wide records in the queue are always
  `skip` (`scope_requires_user`). There is no `--global`.
- `--limit <n>`: most records judged per run (at least 1, default 50). It also caps what one
  `--yes` run can accept.
- `--cursor <c>`: the previous run's `next_cursor`, to continue a long queue.
- `--yes`: apply. A `user` invoker needs an interactive terminal on standard input
  (`INTERFACE_006_USER_PRESENCE_REQUIRED` otherwise, before the store is touched), as for
  `review accept`.

## Verdicts

| Verdict | Meaning | Reasons |
|---|---|---|
| `accept` | Clean: accepted with `--yes`, becomes `authoritative`. | `clean` |
| `skip` | Left `proposed` for a person. | `scope_requires_user`, `invalid_source`, `empty_content`, `subtype_not_allowed`, `conflict`, `migrated_origin`, `duplicate`, `lookup_unavailable`, `revision_conflict` |
| `revise` | Resembles an authoritative record (word overlap 0.30 to 0.80): reported, **not accepted and not written**. | `modifies_authoritative` |

The first reason is the primary one. In detail:

- `duplicate`: overlap of 0.80 or more with an authoritative record of the same type
  (`existing_id`, `score` say which). A record accepted earlier in the same run counts.
- `conflict`: a `contradicts` assertion (proposed or accepted) touches the record.
- `invalid_source`: the record has no source. Any source kind is enough, including
  `agent_session`.
- `subtype_not_allowed`: the subtype is not `decision`, `gotcha`, `convention` or `howto`.
- `migrated_origin`: tagged `origin:migrated`; those are for the user's bulk accept.
- `lookup_unavailable`: the similarity lookup failed (finder error or semantic index
  `unavailable`), so noesis cannot rule out a duplicate and does not guess.
- `revision_conflict`: the record changed between reading and accepting; the run continues.

`revise` records the idea "this modifies something we already know", but v1 does not merge. The
next step is yours: `noesis consolidation propose` or `noesis assertion propose --predicate
supersedes`. (In the domain, `revise` edits a still-proposed record; here the word means "revises
an authoritative one".)

## Result

`applied`, `counts` (`evaluated`, `accepted`, `skipped`, `revise`; with a preview `accepted` is
"would accept"), `items[]` (`id`, `title`, `verdict`, `reasons[]`, `existing_id`, `score`,
`decision_seq`, `replayed`), `next_cursor` (when `--limit` cut the list) and `next_steps`.
Text output prints one line per item.

## Example

```bash
noesis review auto-approve --project docs --json            # preview (same as --dry-run)
noesis review auto-approve --project docs --yes --json      # apply
noesis review log <id> --json                               # actor auto-approve, basis auto_approval
noesis review retract <id> --reason "wrong" --yes --idempotency-key <key> --json
```

Preview of three proposals, one of them a near copy of another:

```text
would accept 2 of 3 proposed (1 skipped, 0 to revise)
  accept 01MA04EZ9DADP0X2CP84FYNTRR Use Neo4j [clean]
  accept 01MA04F0S4V2DWKMWN9KW9R25W Ruff only [clean]
  skip   01MA04F2EG9D7R6SG2E9ARYBWA Use Neo4j store [duplicate] ~01MA04EZ9DADP0X2CP84FYNTRR (0.818)
preview only: pass --yes to apply
```

`review log` of an accepted record shows `actor: {kind: agent, name: auto-approve}`, `basis:
auto_approval` and `reason: "auto-approve: clean (invoked by <kind> <name>)"`. The invoker is in
the reason, not the actor.

## Audit, undo, rerun

- Every automatic acceptance is a normal review decision: `review log <id>` lists it,
  `review retract <id> --reason ... --yes --idempotency-key ...` undoes it. Nothing is deleted.
- Rerunning is safe. Only `proposed` records are read, so an accepted one never returns; each
  accept also carries the derived key `auto-approve:<record_id>:<head_revision>`, so a crash and
  rerun replays instead of writing twice (`replayed: true`). `skip` and `revise` verdicts are not
  stored; a rerun re-judges them and writes nothing. A `duplicate` becomes `clean` again if its
  authoritative twin is retracted.

## Errors

Exit 0 for any run that finishes, skips included. Exit 2: `--dry-run` with `--yes`, `--limit`
below 1, blank `--project` or `--cursor`. Exit 1 with the standard error envelope:
`KNOWLEDGE_204_STORE_NOT_INITIALISED` (run `noesis store init`), `KNOWLEDGE_208` (unknown space),
`INTERFACE_006_USER_PRESENCE_REQUIRED`, `INTEGRATION_103_GRAPH_STORE_UNAVAILABLE`. A failure that
stops a run reports `accepted_before_failure` and `last_accepted_id`; rerun to finish.

## Limits

- An agent can promote its own proposals within one project. That is the point of the command;
  the safeguards are in [ADR-0011](../adr/0011-auto-approval-policy.md).
- Duplicate detection uses word overlap. A near copy visible only to the optional semantic
  index can slip through when the index is absent or lagging.
- Judged by Knowledge records only: Assertions, space-wide and multi-project records stay with
  the user.

## How it is verified

Policy table (clean, duplicate, related, conflicting, invalid source, empty, subtype, space-wide,
migrated), dry-run without writes, concurrent revision, replay and rerun: `tests/unit/knowledge`
(`test_auto_approval_policy.py`, `test_auto_approve_handler.py`, `test_record_reconciler.py`).
Neo4j integration (accept updates authority, review log entry, retract) and CLI envelope, exit
codes and usage errors: `tests/integration`. The docs themselves:
`tests/unit/skills/test_auto_approve_docs.py`. Run `uv run pytest`.
