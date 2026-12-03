---
title: Curate work into records
load_when: Running `noesis curate`, writing your own candidates, or a curation failed and was parked
---

# Curate work into records

```bash
noesis curate brief --brief-file brief.json --dry-run --json    # the curator judges; nothing written
noesis curate apply --decisions-file draft.json --dry-run --json  # your own candidates; no curator
cat draft.json | noesis curate apply --decisions-file - --session <SESSION_ID> --commit <SHA> --json
```

`curate brief` calls a model, so run it only when the user asks (the capture hooks run it by
themselves). `curate apply` stores candidates you wrote, without the curator. Run it from inside
the repository: records go to the project of its name. Everything lands `proposed`; capture never
accepts. `--session` and `--commit` (repeatable) are provenance sources. The file is:

```json
{"candidates": [{
  "kind": "knowledge", "key": "ttl-cache", "title": "Use a TTL cache",
  "body": "Keep tokens in memory.", "subtype": "decision", "reason": "non-obvious choice"
}]}
```

Check `result.items`: each has an `ordinal`, an `outcome` (`recorded`, `proposed`, `revised`,
`successor_proposed`, `skipped`) and the `record_id`. Running the same work again writes nothing
new (`result.replayed`). Outside a git repository `apply` fails with
`INTERFACE_002_NOT_IN_GIT_REPOSITORY` (exit 2).

`apply` is strict: one flawed entry fails the whole call with `KNOWLEDGE_243_CURATION_REJECTED`
(exit 1) and writes nothing; the payload is kept, `error.metadata` lists each rejected entry.
Fix the entries and run `apply` again.

## Failed curations

```bash
noesis [--env-file <path>] curate parked --json            # tickets whose curation failed (works with the store down)
noesis [--env-file <path>] curate retry <TICKET> --json    # retry one, in the foreground
noesis [--env-file <path>] curate retry --all --json       # list what it would retry; add --yes to run
```

`curate brief --dry-run` runs the curator and shows what it would store, without writing and
without parking. A brief is parked when the curator keeps failing or the store cannot be written
(`KNOWLEDGE_241_CURATION_FAILED`, `ticket` in `error.metadata`). Follow its `next_steps`: fix
the cause (the curator `KNOWLEDGE_141`, Neo4j `INTEGRATION_103`, the related lookup
`KNOWLEDGE_245`: run `noesis index sync` or set `NOESIS_CURATOR_RELATED_LOOKUP=off`), then
`curate retry <TICKET>`. A retry resumes at the stage that failed and never writes a record twice.
Old Notes tickets (`<state>/notes/parked`) are not read: drain them with the previous version.
