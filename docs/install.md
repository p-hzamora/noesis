# Installing noesis

noesis comes in two parts; `install.sh` installs both:

1. **The `noesis` command**, a Python 3.14+ package.
2. **The agent skill** (`skills/noesis/SKILL.md`), which tells coding agents how to use the
   command.

## 1. The command

### One-line installer

```bash
curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh | sh
```

**uv is needed.** `install.sh` installs noesis with [uv](https://docs.astral.sh/uv/)
(`uv tool install`, Python 3.14; uv downloads it if the system has none). You do not have to set
uv up yourself:

| Situation | What `install.sh` does |
|---|---|
| `uv` is on your `PATH` | uses it |
| no `uv` | says so, then downloads a private copy into `~/.local/share/noesis/uv` with uv's official installer (`UV_UNMANAGED_INSTALL`); your `PATH` and shell profile are not changed |

`noesis` goes to uv's tool bin dir (usually `~/.local/bin`). Then the script runs
`noesis skills install`, which writes the agent skill (part 2). Git is needed to install from
the repository; `curl` or `wget` to download uv. Run from a checkout (`./install.sh`), it
installs that checkout instead of the repository.

Settings (environment variables):

| Variable | Default | Meaning |
|---|---|---|
| `NOESIS_SOURCE` | this checkout, else `https://github.com/p-hzamora/noesis` | git URL or local path to install |
| `NOESIS_REF` | `main` | branch, tag or commit, for a git source |
| `NOESIS_HOME` | `~/.local/share/noesis` | where the private uv goes |
| `NOESIS_EXTRAS` | none | optional extras, e.g. `semantic` |

Example: to install a given tag with semantic search:

```bash
curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh \
  | NOESIS_REF=<commit-or-tag> NOESIS_EXTRAS=semantic sh
```

To upgrade, run the installer again; it replaces the command and refreshes the skill. To
uninstall:

```bash
curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh | sh -s -- --uninstall
```

Uninstalling removes the skill, the command and the private uv if the installer downloaded one.
Your config (`~/.config/noesis/`) and your records are kept.

For development, `make install` does an editable `uv tool install` of your checkout, so
source edits apply at once.

### Configure and check

```bash
noesis config init                       # writes ~/.config/noesis/.env
noesis store init                        # prepare the configured Neo4j store for capture
noesis doctor                            # check the store, curator CLI and hook registration
```

## 2. The agent skill

The skill is a small stub (`skills/noesis/SKILL.md`, shipped inside the package). It finds the
`noesis` command and loads the guide that matches the installed version
(`noesis skills get noesis`), so it does not go out of date when you upgrade the command.
Install it either way:

```bash
npx skills add p-hzamora/noesis --skill noesis -g   # the standard skills installer, any agent it supports
noesis skills install                               # no Node.js: ~/.claude/skills (or $CLAUDE_CONFIG_DIR/skills); install.sh runs it
```

Check it after upgrading noesis:

```bash
noesis skills status        # current | outdated | missing, and the command that refreshes it
```

`skills status` is read-only and follows a link made by `npx skills add`; for an outdated linked
skill it suggests `npx skills add p-hzamora/noesis --skill noesis -g -y` (`npx skills update` skips a
skill that was added from a local path), otherwise `noesis skills install`.
`noesis skills install|uninstall [--dir PATH]` are safe to re-run and report `created`, `updated`,
`unchanged`, `removed` or `absent`. They refuse a skill folder that is a symbolic link, so they
never overwrite an npx install; `install.sh` leaves such a folder alone.

## 3. Claude Code hooks (optional)

To capture work automatically, add noesis's hooks to Claude Code:

```bash
noesis integrate claude-code install          # preview the change to the active Claude profile
noesis integrate claude-code install --yes    # write it (a timestamped backup is kept)
```

`noesis integrate claude-code uninstall --yes` removes them. See
[agent integration](commands/agent-integration.md).
