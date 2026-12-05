# noesis: guide for agents

noesis captures finished work from agent sessions, lets a curator decide what is worth
keeping, and stores it as proposed records in the user's Neo4j knowledge store. This guide matches the
installed noesis version. Use `noesis <command> --help` for anything not covered here.

## Rules

- Always add `--json`. Parse the envelope: `{"ok": true, "result": ...}` or
  `{"ok": false, "error": {"code", "message", "next_steps"}}`. Branch on `error.code`;
  follow `next_steps` when the user agrees.
- Exit codes: 0 ok, 1 the operation failed, 2 invalid command line (a flag you can fix: a blank
  `--session` or `--parent`, a missing `--session`, `--parent` equal to the session, running
  outside a git repository).
- Never guess commands or flags. If something is not in this guide, run `--help`.
- To record something yourself, use `remember` (`noesis skills get noesis --reference remember`) or `curate apply`
  (`noesis skills get noesis --reference curate`); records start `proposed` and a person decides later. Never edit the store by other means.
- Costly or settings-changing commands (`curate brief`, `curate apply`, `integrate … --yes`)
  only when the user asked for them. `--dry-run` on both shows the result without writing.
- To read what is already known before a task, use `noesis search` (add `--briefing digest` or
  `synthesis` for a briefing; `noesis skills get noesis --reference search`).

## Answer ordinary questions

Choose evidence from the question itself. When someone asks how to tackle a task, lead with
the recommended tools and steps. Attribute a recommendation to a note by its title, or
describe the source in plain language if it has no useful title. Show internal Noesis IDs
only when the user explicitly asks for them. This includes shortened IDs, record/revision
references and node IDs in links. A request for sources can be answered with source names.

- “Why did we choose Neo4j?” Search private project memory. From the project repository run
  `noesis search "Neo4j database choice" --briefing digest --json`. For another project, pass
  `--project <key>` or `--target-root <path>`. Check `result.scope` and `result.warnings`
  before drawing a conclusion, especially if the search covered only space-wide records.
- “Which Neo4j versions are supported today?” Use the host agent’s online search, read the
  current vendor documentation, and link the page supporting the answer.
- “Does our original rationale still hold today?” Look up the recorded rationale locally and
  check the relevant public facts online. Send only the public part of the question online.
  Cite the project record for the original rationale, link the current source for what holds
  today, and explain how the two support your assessment.
- “What is a graph database?” Answer stable general questions directly when you know the answer.

For a project decision, read the digest evidence and check the hit’s project and authority.
If the rationale is unclear or the excerpt is incomplete, inspect the exact revision with
`noesis record get <ID> --revision <N> --json`. Keep the exact reference for verification.
A high rank or a relevant title alone cannot establish why a decision was made. Describe a
proposal as a suggestion. If relevant records disagree, name the sources and explain what
remains unresolved. When only a playbook turns up, say “Your CLI playbook suggests …”.
A scoped search can tell you what it found. It cannot establish that the user has never
built a CLI or that the entire store lacks an example.

An exit status of 0 with `ok: true` and no relevant evidence means you found no supporting
record in the reported scope. A failed lookup means you could not check that source. For a
CLI failure use the exit status and `error.code` to explain what failed. If either lookup in
a mixed question fails, answer from the evidence you could verify and identify the part that
remains open. Ask one focused question only if the missing detail would change the answer.

Answering a question is read-only. When the user explicitly asks to remember new information,
use the remember workflow (`noesis skills get noesis --reference remember`) with the intended project scope and a source for the new
information (for example, `agent_session:<id>` for a reason the user supplied in this session).

## Which env file

The env file decides the state dir (where capture flags and the journal live), the store
connection and the capture thresholds. noesis picks it from the repository, so no flag is needed:

1. Look for `<repo>/.noesis-config` (the nearest one, up to the git root). It holds one line,
   `profile = <name>`. The profile file is
   `~/.config/noesis/profiles/<main repo folder name>/<name>.env`. In a linked git worktree
   the file is usually missing (it is gitignored), so noesis reads the main checkout's
   `.noesis-config` and uses the main checkout's folder name: a worktree and its main
   checkout share one profile.
2. If it exists, run noesis from inside that repo and do not pass any env flag. Every
   command, the Claude Code hooks included, then reads the same profile.
3. If there is no `.noesis-config`, noesis uses `~/.config/noesis/.env`. Tell the user the
   default is in use.
4. Pass `--env-file <path>` only when the user asks for a specific file. It is a global flag,
   so it goes before the subcommand: `noesis --env-file <path> capture on …`. It overrides
   the repository profile.

`NOESIS_ENV_FILE` no longer exists; do not set it. In the examples below, every command runs
from the repository, so no flag appears.

## Capture this session's work

Capture is on by default: installing the hooks is the opt-in, and the first hook of a session
inside a git repository starts a live session (`capture.auto_enable`). Commits are recorded from
repository state at each Stop/SessionEnd hook, whatever tool created them. You do not need
`capture on`; use it for `--mode dry-run`, a `--parent` sub-agent, or to force a session on, and
`capture off` to keep a session off. Each hand-over runs one `claude -p` curator call; set
`NOESIS_CAPTURE_AUTO_ENABLE=false` to opt out globally. To pick a mode or force a session on:

```bash
noesis [--env-file <path>] capture on --session <SESSION_ID> --json            # live: curate into the store
noesis [--env-file <path>] capture on --session <SESSION_ID> --mode dry-run --json   # only store briefs
noesis [--env-file <path>] capture status --session <SESSION_ID> --json        # on/off, pending commits
noesis [--env-file <path>] capture runs --session <SESSION_ID> --json          # journal + curation results
noesis [--env-file <path>] capture runs --json                               # no session: newest runs of all sessions
noesis [--env-file <path>] capture off --session <SESSION_ID> --json
```

The session id: in Claude Code pass `${CLAUDE_SESSION_ID}`; in Codex leave `--session` out
(noesis reads the Codex thread id). Pass `result.session_id` back as `--session` to later
commands. Generated or blank ids, sub-agents (`--parent`), worktrees, hooks and thresholds:
`noesis skills get noesis --reference capture`.

After `capture on` (or whenever the user asks whether capture is working), always verify before you report success:

1. Run `capture status` with the same `--env-file` (or none, if you used none).
2. Check that `result.enabled` is `true`. If it is not, say that capture is not on and
   stop (it is off after `capture off`, outside a git repository, or when `capture.auto_enable`
   is false and no hook or `capture on` has started the session). Do not tell the user that
   capture is on.
3. Check `result.generated` of the `capture on` call you made (every capture command has the
   field; `status` reports `false` because it never generates one). If it is `true`, the id was
   invented, so no hook can match it and this session is not the one the hooks capture: say so, then run `capture on`
   again with the agent's own `--session`. Do not tell the user that capture is on.
4. Tell the user which env file and state dir were used. `capture on` and
   `capture status` include them as `env_file` and `state_dir`.

## References

Load a reference only when its condition applies: `noesis skills get noesis --reference <name>`.

| Load when | Reference |
|---|---|
| Capturing a session: session ids (Codex, no-id harness, generated or blank ids), sub-agents, upgrades, hooks and thresholds | `capture` |
| Capturing in a linked git worktree, or `capture runs` shows `ambiguous_worktree` | `worktrees` |
| Recording a lesson, decision or observation yourself with `noesis remember` | `remember` |
| Running `noesis search`: flags, scope, hits, index state, errors, ranked resources and briefing output | `search` |
| Gathering recorded evidence before a task, or searching for another or planned project | `briefing` |
| Running `noesis curate`, writing your own candidates, or a curation failed and was parked | `curate` |
| Running `noesis store`, `record` or `index` commands, or handling a store or record-write error | `store` |
| Proposing assertions, deciding the review queue, or consolidating overlapping Knowledge | `review` |
| Registering, listing or checking skills, agents, CLI tools or MCP servers with `noesis catalog` | `catalog` |
| Running `noesis import` or fixing imported vault links | `import` |
| Running `doctor`, `config`, `update`, `skills` or `integrate`, or looking up a common error code | `setup` |
