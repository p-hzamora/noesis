<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/noesis-logo-dark.svg">
    <img src="docs/assets/noesis-logo-light.svg" alt="noesis" width="240">
  </picture>
</p>

<h1 align="center">noesis</h1>

<p align="center">
  <b>Memory for coding agents.</b><br>
  Graph + vectors, curated by agents, approved by you.
</p>

<p align="center">
  <a href="#install">Install</a>
  ·
  <a href="docs/cli-cheatsheet.md">Commands</a>
  ·
  <a href="docs/architecture.md">Architecture</a>
  ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

<p align="center">
  <a href="https://github.com/p-hzamora/noesis/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/p-hzamora/noesis/ci.yml?branch=main&label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.14%2B-3776AB?logo=python&logoColor=white" alt="Python 3.14+">
  <img src="https://img.shields.io/badge/Neo4j-graph%20%2B%20vectors-008CC1?logo=neo4j&logoColor=white" alt="Neo4j">
  <img src="https://img.shields.io/badge/status-early%20development-orange" alt="Status: early development">
</p>

<p align="center">
  <img src="docs/assets/demo.gif" alt="A commit is captured by noesis, curated into a proposed decision record, and found again by noesis search in a later session" width="800">
</p>

Capture finished agent work, curate what is worth keeping, and store it as knowledge records.

noesis watches coding-agent sessions (Claude Code and Codex) for units of finished work such as
git commits. It asks an LLM curator which decisions, gotchas, and outcomes are worth
remembering, and stores them as proposed records in a Neo4j knowledge store, with the commits
and the session as sources. Capture never accepts a record; a person reviews them.

> Status: early development. See `docs/architecture.md` for the design and
> `CONTEXT.md` for the vocabulary.

## Install

```bash
curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh | sh
noesis config init                       # writes ~/.config/noesis/.env (skip with --with-neo4j)
noesis doctor                           # checks folders, git, the curator CLI, and whether this checkout is behind origin
```

To have the installer create the Neo4j database too (needs Docker), add `--with-neo4j`. It
generates a password, writes it to `~/.config/noesis/.env`, starts the container on
`127.0.0.1` and initialises the store:

```bash
curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh | sh -s -- --with-neo4j
```

The installer needs [uv](https://docs.astral.sh/uv/), which also provides Python 3.14. If uv is
not on your `PATH`, it downloads a private copy first (your `PATH` and shell profile are not
changed). It then installs the agent skill with `noesis skills install`. From a checkout,
`./install.sh` installs that checkout; `make install` does an editable install for
development. Options and uninstalling: [docs/install.md](docs/install.md).

## Use it from your agent

```bash
noesis skills install                         # teach agents the CLI (install.sh already ran it; or: npx skills add p-hzamora/noesis --skill noesis -g)
noesis skills status                          # after upgrading: is the installed skill current?
```

Then install the hooks for your agent ([Claude Code](#claude-code) or [Codex](#codex)) and run
`noesis doctor`.

Installing the hooks is the opt-in: capture is on by default. The first hook of a session
inside a git repository starts a live capture session (`capture.auto_enable`, env
`NOESIS_CAPTURE_AUTO_ENABLE`, default true); nothing happens outside a repository, and
`noesis capture off` keeps a session off. At each Stop and SessionEnd hook noesis compares the
worktree HEADs with the session's baseline and records every new commit, whatever tool made it
(see [ADR-0009](docs/adr/0009-state-based-capture.md)). `noesis capture runs --session <id>`
shows what happened. Each hand-over runs one [curator](#the-curator) call; set
`NOESIS_CAPTURE_AUTO_ENABLE=false` to opt out globally. `noesis capture on` remains for
`--mode dry-run`, `--parent` sub-agents and forcing a session on.

### Claude Code

```bash
noesis integrate claude-code install          # preview the hooks diff for ~/.claude/settings.json
noesis integrate claude-code install --yes    # write it (a timestamped backup is kept)
noesis integrate claude-code uninstall --yes  # remove every noesis hook and nothing else
```

### Codex

```bash
noesis integrate codex install          # preview the hooks diff for ~/.codex/hooks.json
noesis integrate codex install --yes    # write it, then trust the hooks with /hooks inside Codex
noesis integrate codex uninstall --yes  # remove every noesis hook and nothing else
```

### The curator

Claude Code judges what is worth keeping by default. To use Codex instead, set
`NOESIS_CURATOR_AGENT=codex` in `~/.config/noesis/.env`. It works for any captured agent
([ADR-0010](docs/adr/0010-agent-neutral-capture-and-curation.md)).

## Configuration

Settings come from a repository profile when the repo has a `.noesis-config`
(`profile = <name>`, file in `~/.config/noesis/profiles/<repo>/<name>.env`), otherwise from
`~/.config/noesis/.env`. `--env-file` overrides both. `NOESIS_*` environment variables win over
the file.
`noesis config show` prints the effective values; the generated file documents every key.

## Command line

Find worked examples and every command’s flags in the [Noesis CLI cheat sheet](docs/cli-cheatsheet.md).

```text
noesis -h | --help | --version
```

The groups below match the boxes of `noesis -h`.

**Capture:** bring finished work and knowledge in

```text
noesis capture on [--session ID]   # optional: capture is on by default [--mode live|dry-run] [--parent ID]
noesis capture off|status [--session ID]
noesis capture runs [--session ID] [--children]
noesis remember --as knowledge|experience ...   # capture a record on purpose ([details](docs/commands/remember.md))
noesis import run | file ...                # import a notes vault as proposed records (reads NOESIS_VAULT_DIR)
```

**Memory:** curate, review and maintain what is stored

```text
noesis curate brief --brief-file FILE [--dry-run]   # the curator judges a work brief, then stores proposed records ([details](docs/commands/curate.md))
noesis curate apply --decisions-file FILE|- [--dry-run] # store candidates you wrote, no curator
noesis curate parked
noesis curate retry TICKET|--all [--yes]  # failed curations
noesis review queue|accept|retract|log|repair   # decide what agents proposed
noesis review auto-approve [--yes]               # let noesis accept the clean proposals (previews by default)
noesis consolidation scan|propose|show|list|accept|reject   # merge overlapping accepted knowledge
noesis assertion propose|list               # assertions about records
noesis record revise|get ...                # revise and read records of the knowledge store
noesis store init                           # prepare the Neo4j store
noesis index sync|rebuild|status|model|embedder   # search projections
noesis catalog register|revise|list|show|check|scan|sync   # skills, agents, CLI tools, MCP servers
```

**Recall:** find what is already known

```text
noesis search TEXT [--project P]            # find records and resources; --briefing digest|synthesis for a briefing
```

**Setup:** install, configure and check noesis

```text
noesis doctor [--json]
noesis config show|init [--json]
noesis update check [--json]                # is this checkout behind its origin? (exit 0 always)
noesis integrate claude-code install|uninstall [--settings F] [--yes]
noesis integrate claude-code status [--settings F]
noesis integrate codex install|uninstall|status [--settings F] [--yes]
noesis skills list | get NAME               # guides for agent skills
noesis hook claude-code                     # stdin: Claude Code hook JSON (always exits 0)
noesis hook codex                           # stdin: Codex hook JSON (always exits 0)
```

The hook reads JSON from stdin and exits silently. Other commands with results accept `--json` (a `{"ok": ..., "result" | "error": ...}` envelope) and
`--help`. Exit codes: `0` ok, `1` the operation failed, `2` invalid command line.

New to command-line tools? Read [`docs/cli-primer.md`](docs/cli-primer.md).

For the Neo4j architecture, configuration reference and an end-to-end checklist, read the
[refactor walkthrough](docs/guides/refactor-walkthrough.md).

## Playground

```bash
make sandbox-hook              # simulate a Claude Code session in sandbox/ (dry run)
make sandbox-hook MODE=live    # the same, with the real curator (haiku)
make run ARGS="capture --help"
```

## Development

```bash
make init     # uv sync
make check    # ruff, format check, mypy --strict, import-linter, pytest with coverage
make help     # every target
```

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first; it covers
setup, `make check`, the architecture rules and the commit style. Please follow the
[Code of Conduct](CODE_OF_CONDUCT.md). Security reports: see [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
