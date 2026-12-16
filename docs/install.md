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

### First run

**Shortcut:** `./install.sh --with-neo4j` (or `curl ... | sh -s -- --with-neo4j`) does steps 1 to 3
for you. It needs Docker with Compose. It generates a password into `~/.config/noesis/.env`,
copies `compose.yaml` to `~/.local/share/noesis/`, starts Neo4j on `127.0.0.1` and runs
`noesis store init`. It leaves an already configured password alone, and stops if the Docker
volume exists without a password in your config. Running it again resumes a partial setup.
Choose another project name or ports with `NOESIS_NEO4J_PROJECT`, `NOESIS_NEO4J_BOLT_PORT` and
`NOESIS_NEO4J_HTTP_PORT`. `--uninstall` keeps the database.

`install.sh` installs only the command and the skill (plus uv and Python if needed). It does not
install Docker or Neo4j, set a password, create your config, import notes or download the
embedding model. Do these once, in order. Steps 1 to 4 give you a working store; step 5 is
optional.

1. **Start Neo4j.** Needs [Docker](https://docs.docker.com/engine/install/) with Compose. From a
   checkout of this repository (`compose.yaml` is at its root):

   ```bash
   export NOESIS_NEO4J_PASSWORD='<8 or more characters>'
   docker compose up -d
   ```

   Details, backups and password changes: [Running the knowledge store](workflows/store.md).

2. **Create your config** and put the same password in it (user-side file, never inside a
   repository):

   ```bash
   noesis config init --vault-dir ~/path/to/your/notes   # writes ~/.config/noesis/.env
   # then add NOESIS_NEO4J_PASSWORD=<the password> to that file
   ```

   `--vault-dir` is only needed to import a folder of Markdown notes (step 4).

3. **Initialise and check the store:**

   ```bash
   noesis store init       # schema steps and the default space; safe to repeat
   noesis doctor           # every check should be ok (`update` too, for an install.sh install)
   ```

4. **Import your notes** (optional). Preview first, then apply; reruns are safe:

   ```bash
   noesis import run --verbose     # writes nothing
   noesis import run --yes
   ```

   See [import](commands/import.md). Imported records start as `proposed`.

5. **Semantic search** (optional; plain text search works without it). It needs the `semantic`
   extra, the model and a resident embedder process that stays running:

   ```bash
   curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh | NOESIS_EXTRAS=semantic sh
   noesis index model prepare      # one download, about 133 MB
   ```

   Then run the embedder as a background service so it survives closing the terminal and
   reboots: [Run the embedder in the background](commands/index.md#run-the-embedder-in-the-background).
   When it is running:

   ```bash
   noesis index rebuild --yes      # embeds every record once
   noesis index status             # semantic.runtime should be "running"
   ```

   Without a running embedder, `index rebuild` fails with `RETRIEVAL_101_SEMANTIC_INDEX_UNAVAILABLE`.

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
