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
- To record something yourself, use `remember` (below) or `curate apply`
  (`noesis skills get noesis curate`); records start `proposed` and a person decides later. Never edit the store by other means.
- Costly or settings-changing commands (`curate brief`, `curate apply`, `integrate … --yes`)
  only when the user asked for them. `--dry-run` on both shows the result without writing.
- To read what is already known before a task, use `noesis search` (add `--briefing digest` or
  `synthesis` for a briefing).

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
use the remember workflow below with the intended project scope and a source for the new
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

Capture is off by default. When the user asks to record this session's work in the knowledge store:

```bash
noesis [--env-file <path>] capture on --session <SESSION_ID> --json            # live: curate into the store
noesis [--env-file <path>] capture on --session <SESSION_ID> --mode dry-run --json   # only store briefs
noesis [--env-file <path>] capture status --session <SESSION_ID> --json        # on/off, pending commits
noesis [--env-file <path>] capture runs --session <SESSION_ID> --json          # journal + curation results
noesis [--env-file <path>] capture off --session <SESSION_ID> --json
```

### The session id

noesis stores the session under its own id, `<repo>-<12 hex>`, derived from the id you give it
and from the repository, so the CLI and the hooks always agree. `result.session_id` of every
capture command is that stored id; passing it back as `--session` is stable.

- Claude Code: pass `${CLAUDE_SESSION_ID}`, as in the examples.
- Codex: leave `--session` out. noesis reads the Codex thread id (`CODEX_THREAD_ID`, then
  `CODEX_SESSION_ID`), which stays the same after `codex resume`, so every command finds the
  same session.
- A harness with no session id of its own: leave `--session` out of `capture on`. If
  `NOESIS_SESSION_ID` is exported noesis uses it; otherwise it starts a fresh session and prints
  its id in `result.session_id`. Pass that id as `--session` to every later command (`status`,
  `runs`, `off`); without one they fail with `CAPTURE_202_SESSION_ID_MISSING` (exit 2).
- `result.generated` is `true` when noesis had to choose the id itself (nothing was given and
  nothing was in the environment); it also prints a `warning:` on stderr. No hook can match a
  generated id, because the hooks only know the agent's own session id: the session would never
  be captured. Do not report success; run `capture on --session <the agent's session id>`
  instead (in Claude Code: `${CLAUDE_SESSION_ID}`). Use a generated id only on a harness that
  gives hooks nothing to match, and say so to the user.
- A blank value is never an id. `--session ""` or `--session "  "` (and a blank `--parent`)
  fails with `INTERFACE_003_BLANK_SESSION_ID` (exit 2) before anything is read or written; it is
  not replaced by the environment. A blank `NOESIS_SESSION_ID` or Codex variable counts as not
  set. Only a hook payload with a blank id reaches `CAPTURE_001_INVALID_SESSION_ID`, and hooks
  never fail the session.
- Capture commands work only inside a git repository: outside one they fail with
  `INTERFACE_002_NOT_IN_GIT_REPOSITORY` (exit 2), because the session is stored per repository.
- `capture on` is idempotent: a repeat call keeps the pending commits and the transcript
  cursor, keeps the mode unless you pass `--mode`, and changes nothing.
- A sub-agent gets its own session with `capture on --parent <PARENT_SESSION_ID> --json`. It
  keeps its own pending commits, inherits the parent's mode, and is never given the parent's
  id. `capture runs --session <PARENT_SESSION_ID> --children --json` merges its runs in; each
  run carries its `session_id`. The parent must be switched on (`CAPTURE_201_SESSION_NOT_FOUND`,
  exit 1, if not), must not be blank, and must not be the sub-agent's own session
  (`INTERFACE_004_SELF_PARENT_SESSION`, exit 2); the harness' own id is never used as the parent.
- After upgrading from a noesis that derived ids differently, run `capture on` again in each
  session you want captured; sessions switched on by the older version are not found under the
  new ids (their old state stays where it is).

Linked worktrees of a repository count as one repository.
Details: `noesis skills get noesis worktrees`.

After `capture on`, always verify before you report success:

1. Run `capture status` with the same `--env-file` (or none, if you used none).
2. Check that `result.enabled` is `true`. If it is not, say that capture is not on and
   stop. Do not tell the user that capture is on.
3. Check `result.generated` of the `capture on` call you made (every capture command has the
   field; `status` reports `false` because it never generates one). If it is `true`, the id was
   invented, no hook can match it, and capture will not happen: say so, then run `capture on`
   again with the agent's own `--session`. Do not tell the user that capture is on.
4. Tell the user which env file and state dir were used. `capture on` and
   `capture status` include them as `env_file` and `state_dir`.

Once on, nothing else is needed. After each `git commit` and at the end of each turn, the
Claude Code hooks hand finished work to the curator in the background. A change counts
when the pending commits together reach the size thresholds (`config show`, run with the
same env file; `noesis skills get noesis setup`). If `capture runs` shows `handed_over` without a result yet, the curator is
still running.

## Remember something on purpose

`noesis remember` is the way to record a lesson, decision or observation yourself. It checks the store for
records that resemble yours before writing, and never merges or promotes anything.

```bash
noesis remember --as knowledge --subtype gotcha --title "<short>" --body "<text>" \
  --source commit:<full sha> [--refines catalog:skill:<name>] [--supersedes <ID>] --json
noesis remember --as experience --body "<what happened>" --source agent_session:<id> --json
noesis remember --as knowledge ... --check --json         # report duplicates, write nothing
```

- Same sources, actor and redaction rules as every record write (`noesis skills get noesis store`); knowledge is written `proposed`.
- Scope: the repository of the working directory by default; `--space-wide`, `--project <key>` or
  `--target-root <dir>` choose another. `result.scope` says what applied.
- `--idempotency-key` is optional: by default repeating the same command replays the first result
  (`replayed: true`). `KNOWLEDGE_203` still means the key was used for a different request.
- `result.reconciliation.duplicates` lists records that say almost the same: do not write it
  again; run with `--check` first when unsure, and let the user decide via `noesis consolidation
  propose` (`noesis skills get noesis review`). `related` lists weaker matches.
- `--refines` / `--supersedes` propose assertions (status `proposed`) from the new record; a person
  accepts them. If the record was written but an assertion failed
  (`KNOWLEDGE_296_REMEMBER_PARTIALLY_APPLIED`), rerun the same command with the key in
  `error.metadata.idempotency_key` instead of writing a new record.

## Search the record store

```text
noesis search <query> [--project <key> | --target-root <path> | --all-projects] [--tag <t>]... [--type knowledge|experience]...
                      [--status <s>]... [--limit 1..50] [--include-stale] [--require-semantic] [--semantic]
                      [--need <facet>]... [--runtime claude-code|codex]... [--resource-limit 0..20] [--no-resources]
                      [--briefing none|digest|synthesis] [--budget-chars <n>] [--json]
```

- Scope: the active space. Default project: the git repository you run it in (the same name
  `remember` uses), plus space-wide records. `--project` names another one; `--all-projects`
  searches every project (not together with `--project`). Outside a repository, or for a project the
  space does not have, it searches space-wide records only and says so in `result.warnings`
  (`result.scope.space_wide_only: true`). Search never creates a project.
- Hits (`result.hits[]`, best first): `id`, `type`, `subtype`, `title`, `revision`, `status`,
  `authority`, `project`, `sources`, `revised_at`, `rank`. `authority` is a label, in this order:
  `authoritative`, `experience`, `proposed` / `unreviewed`, `superseded`, `retracted`. Retracted records
  are left out unless `--status retracted`. Treat only `authoritative` as settled; `proposed` is a
  proposal.
- `result.index`: `pending_changes`, `stale_hits`, `filter_shortfall` (fewer hits than `--limit`
  matched the filters) and `semantic.state`: `absent` (not installed or mode `off`), `unavailable`
  (no prepared model, embedder not running, or a rebuild in progress), `lagging` or `ready`.
  Semantic search is optional and English only; when it is missing, text and shared-source search
  still run. Identifier-like queries (backticks, `--flags`, paths, `a.b`, snake_case, camelCase,
  UUIDs, `KEY-123`) keep the text order; semantic only appends records after them.
- Errors: `RETRIEVAL_101_SEMANTIC_INDEX_UNAVAILABLE` (`--require-semantic` while the state is `absent` or
  `unavailable`), `RETRIEVAL_202_INDEX_REBUILD_REQUIRED` (run `noesis index rebuild --yes`),
  `INTEGRATION_103_GRAPH_STORE_UNAVAILABLE` (Neo4j is down). An empty query, `--limit` outside 1..50, or
  `--project` with `--all-projects` is a usage error (exit 2).

Resources (skills, agents, tools ranked for the task; on by default) and `--briefing` output.
Details: `noesis skills get noesis search`.

## Other tasks

- Write your own records with `curate apply`, or retry a parked curation. Details: `noesis skills get noesis curate`.
- `store init`, `record get` / `revise`, store error codes and `index` commands. Details: `noesis skills get noesis store`.
- Assertions, `review` decisions and `consolidation` of overlapping Knowledge. Details: `noesis skills get noesis review`.
- Register capabilities and check what is available with `catalog`. Details: `noesis skills get noesis catalog`.
- Import a vault or a file with `import`, including vault links. Details: `noesis skills get noesis import`.
- Gather evidence before a task, or for another checkout (`--target-root`). Details: `noesis skills get noesis briefing`.
- `doctor`, `config`, `update`, `skills`, `integrate` and common error codes. Details: `noesis skills get noesis setup`.
