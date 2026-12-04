# `doctor`, `config`, `skills`, `update`

Setup and housekeeping. Flow: [setup](../workflows/setup.md). Installing the command and
the skill: [install](../install.md).

| Command | Does | Options |
|---|---|---|
| `doctor` | Check configuration, folders and required executables (state dir, git, curator CLI, hooks, graph store, update). Exit 1 if anything fails. The `graph_store` check reports Neo4j reachable with its applied schema steps; unreachable, rejected credentials or a missing step fail it (`noesis store init` is the fix for a missing step); an unset `NOESIS_NEO4J_PASSWORD` is only a warning. | |
| `config show` | Print the effective settings and the file they were read from. | |
| `config init` | Write a commented configuration file to `~/.config/noesis/.env` (or `--env-file`). | `--vault-dir <path>` writes `NOESIS_VAULT_DIR` (the vault `import run` reads); `--force` overwrites an existing file |
| `skills list` | List the guides this noesis version ships, each with its references (`name`, `title`: the reference's first heading). | |
| `skills get <name>` | Print a guide, what an agent reads before using noesis (e.g. `noesis`); it ends with a References table saying when to load each reference. With `--reference <name>`, print only that reference (`skill_guides/<guide>/references/<name>.md`), loaded on demand when its condition applies; the name is the one the table shows (e.g. `capture`). An empty value is a usage error (exit 2); an unknown name is `INTEGRATION_001_SKILL_GUIDE_NOT_FOUND` (exit 2) with the `available` names. JSON carries `reference` (the name, null for the guide) and `references` (`name`, `title`). | `--reference <name>` |
| `skills install` | Write this version's skill stub to `<dir>/noesis/SKILL.md`; reports `created`, `updated` or `unchanged`. Safe to re-run; `install.sh` runs it. Refuses a linked skill folder (`INTEGRATION_108_SKILL_PATH_IS_LINK`); a write failure is `INTEGRATION_109_SKILL_WRITE_FAILED` (exit 1). | `--dir <path>` (default `$CLAUDE_CONFIG_DIR/skills` or `~/.claude/skills`) |
| `skills status` | Compare the installed stub with this version's: `current`, `outdated` or `missing`. Read-only; follows a skill folder linked by `npx skills add` (`linked: true`). `next_steps` names the refresh command: `npx skills add p-hzamora/noesis --skill noesis -g -y` for a linked skill (re-adding from GitHub also covers one added from a local path, which `npx skills update` skips), `noesis skills install` otherwise. Exit 0. | `--dir <path>` |
| `skills uninstall` | Remove the stub `skills install` wrote; reports `removed` or `absent`. | `--dir <path>` |
| `update check` | Compare the checkout noesis runs from with its origin. Exit 0 for every verdict. | |
