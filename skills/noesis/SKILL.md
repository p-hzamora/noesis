---
name: noesis
description: Capture finished work into the knowledge store, remember knowledge directly with `noesis remember`, search past decisions and gotchas with `noesis search`, import a notes vault, and manage failed curations with the `noesis` CLI.
when_to_use: Use when the user asks to remember work or knowledge, turn capture off or on, check what was captured, search past decisions and gotchas, import a vault, or retry a parked curation.
argument-hint: "[capture on|off|status|runs | curate apply|parked|retry | remember | search <text> | import]"
---

# noesis

This stub finds the CLI, finds the env file this repo's hooks use, and loads the guide
that matches the installed version.

## 1. Resolve the CLI

Run `noesis --version`. If it fails with "command not found", tell the user noesis is not
installed (`curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh | sh`)
and stop. Do not try other
executables and do not guess commands.

## 2. Check which config the repo selects

noesis picks its config from the repo itself. The env file sets the state dir, the store connection and
the capture thresholds. The hooks use the same lookup, so no flag is needed.

1. Look for `<repo>/.noesis-config` (or the nearest one up to the git root). It holds
   `profile = <name>`, and the profile file is
   `~/.config/noesis/profiles/<main repo folder name>/<name>.env`. In a linked git worktree
   the file is usually missing (it is gitignored), so noesis falls back to the
   main checkout's `.noesis-config` and the main checkout's folder name.
2. If it exists, run noesis from inside the repo with no env flag.
3. If it does not exist, noesis uses `~/.config/noesis/.env`. Tell the user the default is
   in use.
4. Pass `--env-file <path>` only when the user asks for a specific file. It is a global
   flag, so it goes before the subcommand: `noesis --env-file <path> capture on …`.
   `NOESIS_ENV_FILE` no longer exists; do not set it.

## 3. Load the version-matched guide before running any other noesis command

```text
noesis skills get noesis
```

Follow that guide. The guide ends with a References table; load a reference only when its
condition applies, with `noesis skills get noesis --reference <name>`. Prefer
`--json`; use `noesis <command> --help` for anything it does not cover. If `skills get` is unknown, the installed noesis is too old: say so and use
`--help` for read-only discovery only.

## 4. Capture is on by default

Installing the hooks is the opt-in: the first hook of a session inside a git repository starts
capture (`capture.auto_enable`, default true), and commits are recorded from repository state,
whatever tool made them. Do not run `capture on` first. Use `capture status` to check, `capture
off` to keep a session off, and `capture on` only for `--mode dry-run`, a `--parent` sub-agent,
or to force a session on.

## 5. After `capture on`, verify

Run `capture status` from the same repo, with the same `--env-file` (or none). Check that
`enabled` is `true`. Then tell the user which env file and state dir were used.
If `enabled` is not `true`, say that capture is not on. Do not report success. Also check
`generated` in the `capture on` result: `true` means noesis invented the session id, no hook can
match it, and capture will not happen (it prints a warning on stderr too); redo `capture on`
with `--session`.

## This session

Session id for `--session`: `${CLAUDE_SESSION_ID}`

noesis derives the id it stores from this value and the repository, and prints it as
`result.session_id`; pass that value back as `--session` for later commands. A blank
`--session` is an error (exit 2). Non-Claude agents (Codex reads its own thread id) omit
`--session` on `capture on` and pass back `result.session_id`; if `result.generated` is `true`
the id was invented and no hook can match it. A sub-agent uses
`capture on --parent <parent session id>`. After upgrading noesis, run `capture on` again;
sessions switched on by an older version are not found.
