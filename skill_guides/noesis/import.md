---
title: Import a vault or a file into the record store
load_when: Running `noesis import` or fixing imported vault links
---

# Import a vault or a file into the record store

```bash
noesis [--env-file <path>] import run --json --verbose          # preview: reads NOESIS_VAULT_DIR, assesses, writes nothing
noesis [--env-file <path>] import run --yes --json              # apply
noesis [--env-file <path>] import run --yes --update --json     # also revise / supersede records whose note changed
noesis [--env-file <path>] import run --strict --json           # refuse (IMPORT_201) when any note is blocked
noesis [--env-file <path>] import file <path> [--title <text>] [--subtype <slug>] [--project <key>] [--tag <tag>]... [--dry-run] --json
```

`import run` previews unless `--yes` is given; `--verbose` adds one row per note (path order) to
`result.notes`. It needs `NOESIS_VAULT_DIR` (`CORE_002_VAULT_NOT_CONFIGURED` when unset) and the
store (`noesis store init` first, `KNOWLEDGE_204_STORE_NOT_INITIALISED` otherwise). Locators use
`vault://<vault_key>/<relative path>`; the key is `NOESIS_IMPORT_VAULT_KEY` or the vault folder
name (letters, digits, `.`, `_`, `-`; otherwise `CORE_001_INVALID_CONFIGURATION`). Files are only
read, never written. Every imported record is graph-owned, `proposed`, and tagged `origin:migrated`
(`import run`) or `origin:imported` (`import file`); the run is resumable and a rerun is safe.

Per-note `outcome`: `created`, `unchanged`, `changed_in_vault` (the note changed; add `--update` to
act on it), `revised` (a `proposed` record got a new revision), `successor_proposed` (an accepted
record's note changed; a new `proposed` record was linked to it), `skipped_empty` (nothing left
after normalisation, e.g. a links-only index), `blocked`. A note is blocked with `reason`
`not_text`, `invalid_header`, `invalid_id`, `duplicate_id`, `invalid_scope` (interop), or
`id_conflict`, `target_closed`, `revision_conflict`, `idempotency_key_reused`, `invalid_metadata`
(Knowledge, `detail` holds its code). A `successor_proposed` row names the accepted record
(`target_record_id`) and the `supersedes` assertion proposed between them (`assertion_id`); both wait
in `noesis review queue`. With blocked notes the run still exits 0 with `complete: false`; read the
`blocked_reasons` counts and the rows. Wiki links become their text, sections holding only links
are removed, code is left alone. Warnings: `legacy_header` (no `noesis:` block), `dropped_tag:<tag>`
and `ignored_field:<key>` (a top-level header key that is not imported; report these to the user).

`import file` registers one file (anywhere on disk) by its resolved path; `--dry-run` shows the
outcome without writing. A header `id` is ignored, so a copy of a migrated note is a new record.
It fails with `IMPORT_102_FILE_READ_FAILED` (path missing, not a file, unreadable) or
`IMPORT_203_FILE_NOT_IMPORTABLE` (`metadata.reason`: `not_text`, `invalid_header`, `empty_body`, or a
Knowledge block reason such as `invalid_metadata` for a bad `--subtype`, `--project` or `--tag`).
Usage errors (exit 2): `import file` without a path, `--update` or `--strict` on `import file`,
`--dry-run` on `import run`.

Codes: `IMPORT_101_VAULT_READ_FAILED` (vault folder missing or a note unreadable; `metadata.path`),
`IMPORT_102_FILE_READ_FAILED`, `IMPORT_201_BLOCKING_FINDINGS` (`--strict` and a blocked note;
`metadata.blocked_reasons`, `metadata.paths`; nothing written), `IMPORT_203_FILE_NOT_IMPORTABLE`.

Next steps: a preview ends with the exact apply command; an apply with `changed_in_vault` notes lists
`noesis import run --yes --update`; with blocked notes, `noesis import run --verbose`. Migrated records stay
`proposed` until the user accepts them. When the user asks, preview the bulk accept with
`noesis review accept --tag origin:migrated --all --json` (writes nothing) and report the counts. Only
the user applies it, by running `noesis review accept --tag origin:migrated --all --yes` in their own
terminal; never add `--yes` yourself (`noesis skills get noesis review`).

## Imported vault links

`import run` previews wiki links, embeds and relative Markdown note links as well as records.
Run `store init` after upgrading to install the `links` schema step before `import run --yes`.
JSON includes `links` occurrence counts and `link_sets` outcomes; `--verbose` lists ambiguous
targets and their candidate paths. Only resolved links to imported records become graph edges;
no unresolved stub is stored. An unchanged apply backfills links without re-importing records.
Changed notes defer outgoing edges unless `--update` is given; proposed successors own their
outgoing edges while incoming links stay on the accepted record. Link classes do not block
`--strict`. After a busy-store error, rerun the same import. `import file` has no link pass.

A current-layout note's top-level `related: [{id, relation}]` becomes typed `RELATES_TO` edges
in the same link set. `relation` is one of refines, part_of, contains, implements, consumes,
extends, contradicts, supersedes; they are plain edges, never Assertions, and search does not
follow them. `id` is `<repo>--<kind>--<slug>`: the note named `<slug>` under `repos/<repo>/`, else
the one note with that name in the vault (two or more is ambiguous). JSON adds a `relations`
block (resolved, dangling, ambiguous, not_imported, self, unknown_relation, invalid_relation);
`--verbose` rows list the unresolved entries under `unresolved_relations`. No stub records, and
relation classes never block `--strict`. A top-level `commit` (7-40 hex) becomes a `commit`
Source, de-duplicated with `noesis.sources`; `branch` and top-level `sources` stay ignored.
