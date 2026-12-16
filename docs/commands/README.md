# Command reference

What each `noesis` command takes and prints. For what happens inside a command, layer by
layer, see [workflows](../workflows/README.md); for the ideas behind the CLI, see the
[CLI primer](../cli-primer.md).

| Group | Page |
|---|---|
| `capture on \| off \| status \| runs` | [capture.md](capture.md) |
| `curate brief \| apply \| retry \| parked` | [curate.md](curate.md) |
| `record revise \| get`, `store init` | [record.md](record.md) |
| `search` | [search.md](search.md) |
| `remember` | [remember.md](remember.md) |
| `review auto-approve` | [auto-approve.md](auto-approve.md) |
| `index sync \| rebuild \| status` | [index.md](index.md) |
| `catalog register \| revise \| list \| show \| check \| scan \| sync` | [catalog.md](catalog.md) |
| `consolidation scan \| propose \| show \| list \| accept \| reject` | [consolidation.md](consolidation.md) |
| `hook claude-code \| codex`, `integrate claude-code \| codex install \| uninstall \| status` | [agent-integration.md](agent-integration.md) |
| `doctor`, `config show \| init`, `skills list \| get \| install \| status \| uninstall`, `update check` | [setup.md](setup.md) |

## Every command

- The hook reads JSON from stdin and exits silently. For commands with results, `--json` prints one envelope instead of text: `{"ok": true, "result": {...}}` on success,
  `{"ok": false, "error": {"code", "title", "message", "metadata", "next_steps"}}` on failure.
- `--help` describes the command.
- Top-level `noesis --env-file <file>` overrides the configuration file (default: the
  repository's `.noesis-config` profile, else `~/.config/noesis/.env`). `--version` prints the version.
- Exit codes: `0` ok, `1` the operation failed, `2` invalid command line.
