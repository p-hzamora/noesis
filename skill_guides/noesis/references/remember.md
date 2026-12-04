# Remember something on purpose

`noesis remember` is the way to record a lesson, decision or observation yourself. It checks the store for
records that resemble yours before writing, and never merges or promotes anything.

```bash
noesis remember --as knowledge --subtype gotcha --title "<short>" --body "<text>" \
  --source commit:<full sha> [--refines catalog:skill:<name>] [--supersedes <ID>] --json
noesis remember --as experience --body "<what happened>" --source agent_session:<id> --json
noesis remember --as knowledge ... --check --json         # report duplicates, write nothing
```

- Same sources, actor and redaction rules as every record write (`noesis skills get noesis --reference references/store.md`); knowledge is written `proposed`.
- Scope: the repository of the working directory by default; `--space-wide`, `--project <key>` or
  `--target-root <dir>` choose another. `result.scope` says what applied.
- `--idempotency-key` is optional: by default repeating the same command replays the first result
  (`replayed: true`). `KNOWLEDGE_203` still means the key was used for a different request.
- `result.reconciliation.duplicates` lists records that say almost the same: do not write it
  again; run with `--check` first when unsure, and let the user decide via `noesis consolidation
  propose` (`noesis skills get noesis --reference references/review.md`). `related` lists weaker matches.
- `--refines` / `--supersedes` propose assertions (status `proposed`) from the new record; a person
  accepts them. If the record was written but an assertion failed
  (`KNOWLEDGE_296_REMEMBER_PARTIALLY_APPLIED`), rerun the same command with the key in
  `error.metadata.idempotency_key` instead of writing a new record.
