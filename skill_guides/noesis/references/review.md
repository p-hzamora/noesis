# Assertions and review (Neo4j)

An assertion says how two records relate; every proposal waits in a queue for a decision. Both
need the `review` schema step (`noesis store init`; without it every command below exits 1 with
`KNOWLEDGE_204`, `metadata.missing_steps: ["review"]`).

```bash
noesis assertion propose --predicate supports|contradicts|supersedes|recommends \
  --subject <ID> --object <ID> [--evidence <ID>]... --rationale "<why>" \
  --source <kind>:<locator> [--project <key>] [--tag <tag>]... --idempotency-key <key> --json
noesis assertion list --about <ID> [--role subject|object|evidence|any] [--predicate <p>]... [--status <s>]... --json
noesis review queue [--project <key> | --global] [--type knowledge|assertion] [--predicate <p>] [--limit <n>, default 50] [--cursor <c>] --json
noesis review accept <ID>@<REV> [<ID>@<REV> | <ID>]... [--reason "<why>"] [--yes] --json
noesis review retract <ID> --reason "<why>" [--yes] --json
noesis review log <ID> --json
noesis review repair [--yes] --json
noesis review auto-approve [--project <key>] [--limit <n>] [--cursor <c>] [--dry-run | --yes] --json
```

- `assertion propose` is space-wide unless you pass `--project` (there is no git fallback here).
  It needs `--idempotency-key`, `--rationale` and at least one `--source`. Evidence ids are
  Experience, Knowledge or Source records. A `supersedes` is Knowledge over Knowledge or Assertion
  over Assertion, in one project; it may be proposed while its subject is still `proposed`.
- Without `--yes`, `review accept`, `review retract` and `review repair` only preview: they run
  every check, print the result with `applied: false` and write nothing. Accepting Knowledge needs
  the head revision you judged, as `<ID>@<REV>` (`review queue` prints it that way; `record get`
  shows it); accepting an Assertion takes a bare `<ID>`. The old form `<ID> --expected-revision <N>`
  still works for one record.
- `review accept` takes several ids and decides them in the order given, each in its own
  transaction; `--reason` applies to all. One failing record does not stop the others. A store-wide
  failure (store down, missing schema step) stops the run: the error then carries
  `accepted_before_failure` and the ids written, and a rerun of the same command replays them.
  `--idempotency-key` is optional on `review accept` and `review retract`: noesis derives it from
  the request, so repeating the same command replays instead of deciding twice. A different
  `--reason` is a different request. An explicit key is allowed for one id only.
- The JSON of `review accept` is always a list: `result: {applied, counts: {requested, accepted,
  failed}, items: [...]}` with one item per id (id, outcome, type, status, pinned_revision,
  decision_seq, basis, effects, conflicts, applied, replayed). In a preview `accepted` counts what
  would be accepted and `outcome` is `would_accept`. If any record failed, the exit code is 1 and
  `error.code` is `KNOWLEDGE_297_REVIEW_ACCEPT_INCOMPLETE`; `error.metadata` holds the same
  `applied`, `counts` and `items`, every record included, a failed item with `code`, `message`
  and `next_steps`. With one id the original error and code are returned as they are.
- A preview of a `supersedes` assertion together with its still-proposed subject fails in the
  preview (`KNOWLEDGE_222`), because nothing is applied yet: accept the subject first, then the
  assertion in a later call.
- What you may decide: an agent accepts, rejects or retracts only a record whose project is named
  (for `supersedes`, the same project on both ends), and accepts an assertion only with at least one
  evidence record. Everything space-wide is the user's. `review queue` shows `requires`
  (`user` or `agent_or_user`) and `decidable_by_caller` for each item, and `head_revision` for
  knowledge (text output: `<ID>@<REV>`, ready to paste); leave the others alone.
- Accepting a `supersedes` marks the object `superseded` (its `effective_status` reads that at once).
  If the process died in between, repeat the same accept (same key) or run `review repair --yes`.
  Nothing is deleted: `record get` still returns retracted and superseded records, and
  `review log` lists every decision with actor, basis and reason.
- Bulk accept: `noesis review accept --tag <tag> --all` previews the counts (`matched`, `proposed`,
  `skipped_not_proposed`) and a sample of up to 10 records, for any actor. Report them to the user.
  Only the user applies it (`--yes`, in their own terminal): an agent that adds `--yes` gets
  `KNOWLEDGE_022` before the store is touched, and so does an agent that tries to apply it by
  another route. It accepts Knowledge only, one record per transaction, with basis `migration`;
  a rerun finishes what an interruption left. It takes no `<ID>`, `--expected-revision` or
  `--idempotency-key`.
- Auto-approve: `noesis review auto-approve --project <key> --json` previews which proposed Knowledge noesis would accept
  (`accept`, `skip` for a person, `revise` = resembles an authoritative record; reported, never written).
  `--yes` applies; each accept is logged as agent `auto-approve`, basis `auto_approval`, and
  `review retract` undoes it. Report the counts to the user. Details: docs/commands/auto-approve.md.
- The user's `--yes` on `review accept` or `review retract` (single or bulk) needs an interactive
  terminal on standard input; otherwise `INTERFACE_006_USER_PRESENCE_REQUIRED`. If you meet it, tell
  the user to run the command themselves; do not look for a way around it.
- Codes (all exit 1): `KNOWLEDGE_020` invalid assertion (`metadata.field` names what to fix; also an
  id that is not in the space), `KNOWLEDGE_021` transition not allowed from the current status
  (`record get`), `KNOWLEDGE_022` not yours to decide (ask the user), `KNOWLEDGE_023` an agent
  accept needs evidence (propose with `--evidence`), `KNOWLEDGE_220` another decision won (`review
  log`, re-evaluate), `KNOWLEDGE_221` the same statement is already live (`metadata.existing_id`),
  `KNOWLEDGE_222` an end is retracted, superseded or, for `supersedes`, not both accepted (accept
  the subject first), `KNOWLEDGE_223` Knowledge accept without a revision (`<ID>@<REV>`),
  `KNOWLEDGE_224` the record has no status (an Experience, Source, Project), `KNOWLEDGE_297`
  several ids and at least one failed (see above), `INTERFACE_006` above.
  A usage error is exit 2. The same key with another request is `KNOWLEDGE_203`.

## Consolidation (overlapping accepted Knowledge)

A consolidation proposes one new Knowledge record (the successor) for 2..10 overlapping accepted
Knowledge records and a proposed `supersedes` from it to each original. It needs the
`consolidation` schema step (`noesis store init`). Originals, their links and assertions are never
changed, merged or deleted; nothing is accepted until review.

```bash
noesis consolidation scan --record <ID> | --project <key> | --global [--limit 5] [--anchors 20] [--cursor <c>] [--include-dismissed] --json
noesis consolidation propose --member <ID> --member <ID> [...] --title "<t>" --body "<b>" --rationale "<why>" \
  [--tag <tag>]... [--source <kind>:<locator>]... [--reconsider <CID>] [--dry-run] --idempotency-key <key> --json
noesis consolidation show <CID> --json
noesis consolidation list --project <key> | --global [--state <s>] [--limit 20] [--cursor <c>] --json
noesis consolidation accept <CID> [--reason "<why>"] [--yes --idempotency-key <key>] --json
noesis consolidation reject <CID> --reason-kind distinct|poor_draft|other --reason "<why>" [--yes --idempotency-key <key>] --json
```

- `scan` is read-only and ranks candidates from lexical search and shared graph neighbours; ranks
  are not a semantic-equivalence claim. You write the successor's title and body yourself.
- Members: accepted, not superseded, same subtype and project. A proposed `origin:migrated` member
  is refused with the next step `noesis review accept --tag origin:migrated --all --yes`: report
  it to the user, never run it.
- `accept`/`reject` without `--yes` preview. Authority follows review: project consolidations are
  yours or the user's, space-wide ones only the user's. Accepting supersedes the originals; their
  recommendations and supports are not transferred to the successor.
- A failed step exits 1 (`KNOWLEDGE_295` with `metadata.steps`, or the step's own code) after earlier
  steps committed; nothing is rolled back. Rerun the same command with the same idempotency key.
- Codes: `KNOWLEDGE_090` invalid request, `KNOWLEDGE_091` ineligible member (`metadata.cause`),
  `KNOWLEDGE_093` closed, `KNOWLEDGE_190` similarity lookup unavailable, `KNOWLEDGE_290` not found,
  `KNOWLEDGE_291` member already in an open consolidation, `KNOWLEDGE_292` pair judged distinct
  (pass `--reconsider <CID>` only if the user wants it), `KNOWLEDGE_294` proposals incomplete
  (rerun propose with its key).
