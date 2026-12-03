---
title: Setup and diagnosis
load_when: Running `doctor`, `config`, `update`, `skills` or `integrate`, or looking up a common error code
---

# Setup and diagnosis

```bash
noesis [--env-file <path>] doctor --json                       # state dir, git, curator CLI, hooks, graph_store (Neo4j reachable + schema steps; warn only without a password), update (warn only)
noesis [--env-file <path>] config show --json                  # effective settings and their file
noesis [--env-file <path>] config init [--vault-dir <folder>] # create the env file (default ~/.config/noesis/.env); the vault is read only by `import run`
noesis update check --json                             # behind / ahead / diverged / up_to_date / unknown vs origin; exit 0 always
noesis skills install [--dir <path>] --json            # write this version's skill stub (default ~/.claude/skills); skills uninstall removes it
noesis skills status [--dir <path>] --json             # installed stub current | outdated | missing (read-only); next_steps names the refresh
noesis integrate claude-code status --json             # hooks in the user settings file only
noesis integrate claude-code install                   # preview; add --yes to write
```

`integrate claude-code status` and `doctor` inspect only the user settings file
(`~/.claude/settings.json`) by default. Project hooks in `<repo>/.claude/settings*.json`
are not included. To inspect a project file, pass
`integrate claude-code status --settings <repo>/.claude/settings.json`.

Common error codes: `CORE_002_VAULT_NOT_CONFIGURED` (`import run` needs `NOESIS_VAULT_DIR`; run `config init --vault-dir`),
`INTERFACE_003_BLANK_SESSION_ID` (a blank `--session` or `--parent`; exit 2),
`INTERFACE_004_SELF_PARENT_SESSION` (`--parent` is the session itself; exit 2),
`CAPTURE_001_INVALID_SESSION_ID` (a blank id that reached the domain, in practice a hook payload),
`CAPTURE_202_SESSION_ID_MISSING` (no `--session` and none in the environment, exit 2; run
`capture on` and pass back `result.session_id`),
`CAPTURE_201_SESSION_NOT_FOUND` (`--parent` names a session that was never switched on),
`KNOWLEDGE_241_CURATION_FAILED` (curation failed and the ticket is parked; see `curate parked`),
`KNOWLEDGE_243_CURATION_REJECTED` (`curate apply` rejected an entry; the payload was kept),
`INTERFACE_002_NOT_IN_GIT_REPOSITORY` (run `capture` and `curate apply` from inside the repository),
`INTEGRATION_101_AGENT_SETTINGS_INVALID` (the settings file is not valid JSON).
