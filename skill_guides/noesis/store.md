---
title: The record store (Neo4j)
load_when: Running `noesis store`, `record` or `index` commands, or handling a store or record-write error
---

# The record store (Neo4j)

`remember`, `record` and `store` keep structured records in a local Neo4j database, separate from the vault.
They need `NOESIS_NEO4J_PASSWORD` in the user's profile or environment; never put it in a file
inside a repository. Run from inside the repository: the record's project defaults to its name.

```bash
noesis store init --json                                  # once: applies schema steps, creates the default space
noesis record revise <ID> --expected-revision <N> --body "<new text>" --idempotency-key <key> --json
noesis record get <ID> [--revision <N>] --json
```

- `--idempotency-key` is required on every `record revise` (a missing one is
  exit 2 and nothing is touched) and optional on `remember` (Remember something on purpose, in `noesis skills get noesis`). Make it deterministic from the work (for example
  `<session id>-<commit sha>-<slug>`), not random: a retry must repeat it. The same key and request
  returns the first record (`result.replayed: true`) without writing; the same key with another
  request fails with `KNOWLEDGE_203_IDEMPOTENCY_KEY_REUSED` (pick a new key only if you really
  changed the request).
- On `INTEGRATION_103_GRAPH_STORE_UNAVAILABLE` the outcome may be unknown
  (`error.metadata.commit_outcome: unknown`): retry with the same key; if the record exists you get
  it back, otherwise it is written once. Do not report the record as stored until a call succeeds.
  Never loop: tell the user to start Neo4j and run `noesis doctor`.
- For `remember`, supply at least one source: `--source <kind>:<locator>` (repeatable; kinds `commit` with the
  full sha, `agent_session`, `file_version` as `vault://<vault_key>/<path>`, `url`, `work_brief`) and
  `--source-id <ULID>` for a source already stored. `--body -` reads the text from stdin; the body
  is never read from stdin implicitly.
- The actor is set by noesis: `agent` when you run inside a harness, never a flag. Do not try to
  pass yourself off as the user.
- Knowledge is captured as `proposed`; a person decides later. `record revise` works on proposed
  knowledge only and needs `--expected-revision` (the head from `record get`):
  `KNOWLEDGE_202_REVISION_CONFLICT` means someone else revised it, so `record get`, re-apply, retry
  with a new key. Experiences cannot be revised (`KNOWLEDGE_207_RECORD_NOT_REVISABLE`).
- `noesis store init` is for a person or setup step, and only when `KNOWLEDGE_204_STORE_NOT_INITIALISED`
  says so (its `next_steps` name the command; run it if the user agrees). Its result lists
  `applied_steps`, `already_applied_steps` and the `default_space`; there is no schema version.
- Codes you may meet (all exit 1): `INTEGRATION_103` store unreachable, `INTEGRATION_104` wrong
  user or password (tell the user; do not retry), `INTEGRATION_105` busy (retry once with the same
  key), `INTEGRATION_106`/`INTEGRATION_107` store defects (report them), `KNOWLEDGE_201` unknown
  id or another space, `KNOWLEDGE_202` stale revision, `KNOWLEDGE_203` key reused,
  `KNOWLEDGE_204` store not initialised, `KNOWLEDGE_205` a `--source-id` not in the space,
  `KNOWLEDGE_207` not revisable, `KNOWLEDGE_208` space missing (`store init`).

## Index commands

`noesis index sync [--wait-seconds <n>]`, `noesis index rebuild [--projection <name>] --yes` and
`noesis index status [--verify]` keep search projections up to date. The only projection is the
optional `semantic` one (installed with `noesis[semantic]`, set up by the user with `noesis index
model prepare`, `noesis index embedder serve` and `noesis index rebuild --yes`); without it each
command reports `projections: []`, the feed's `head_sequence` and a warning, writes nothing and
exits 0. `index status` shows a `semantic` block with a `next_step`; never start the embedder or
download the model on the user's behalf. `rebuild` without `--yes`, or naming an unregistered
`--projection`, is a usage error (exit 2). Text search needs none of them.

Install the extra with `install.sh` and `NOESIS_EXTRAS=semantic`, never as the bare name
`noesis[semantic]`: that resolves an unrelated PyPI package of the same name.
The embedder is meant to run as a user service started at login, so capture's detached `index sync`
and `search` always find it (macOS: a LaunchAgent `com.noesis.embedder` running
`noesis index embedder serve` with `RunAtLoad` and `KeepAlive`, loaded with
`launchctl bootstrap gui/$(id -u) <plist>`; Linux: a systemd user unit `noesis-embedder.service`, see
`docs/commands/index.md`, "Run the embedder in the background"). Check it with `index status`: `semantic.runtime`
`running` means it answers. When it is `not_running`, tell the user to start or reload the service;
do not run `serve` yourself.
