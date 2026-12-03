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
- To record something yourself, use `remember` or `curate apply` (below); records start
  `proposed` and a person decides later. Never edit the store by other means.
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

### Worktrees

Every worktree of a repository is one repository: commits made in a linked worktree are
captured (even when the hook reports the main checkout as the working directory), the brief
records the branch the commit was made on, and the records go to the main repository's project,
`<main repo folder name>`. If two worktrees committed within two minutes and the command
does not say which one, noesis records neither and `capture runs` shows `ambiguous_worktree`:
tell the user, and have them commit again.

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
same env file). If `capture runs` shows `handed_over` without a result yet, the curator is
still running.

## Curate work into records

```bash
noesis curate brief --brief-file brief.json --dry-run --json    # the curator judges; nothing written
noesis curate apply --decisions-file draft.json --dry-run --json  # your own candidates; no curator
cat draft.json | noesis curate apply --decisions-file - --session <SESSION_ID> --commit <SHA> --json
```

`curate brief` calls a model, so run it only when the user asks (the capture hooks run it by
themselves). `curate apply` stores candidates you wrote, without the curator. Run it from inside
the repository: records go to the project of its name. Everything lands `proposed`; capture never
accepts. `--session` and `--commit` (repeatable) are provenance sources. The file is:

```json
{"candidates": [{
  "kind": "knowledge", "key": "ttl-cache", "title": "Use a TTL cache",
  "body": "Keep tokens in memory.", "subtype": "decision", "reason": "non-obvious choice"
}]}
```

Check `result.items`: each has an `ordinal`, an `outcome` (`recorded`, `proposed`, `revised`,
`successor_proposed`, `skipped`) and the `record_id`. Running the same work again writes nothing
new (`result.replayed`). Outside a git repository `apply` fails with
`INTERFACE_002_NOT_IN_GIT_REPOSITORY` (exit 2).

`apply` is strict: one flawed entry fails the whole call with `KNOWLEDGE_243_CURATION_REJECTED`
(exit 1) and writes nothing; the payload is kept, `error.metadata` lists each rejected entry.
Fix the entries and run `apply` again.

## The record store (Neo4j)

`remember`, `record` and `store` keep structured records in a local Neo4j database, separate from the vault.
They need `NOESIS_NEO4J_PASSWORD` in the user's profile or environment; never put it in a file
inside a repository. Run from inside the repository: the record's project defaults to its name.

```bash
noesis store init --json                                  # once: applies schema steps, creates the default space
noesis record revise <ID> --expected-revision <N> --body "<new text>" --idempotency-key <key> --json
noesis record get <ID> [--revision <N>] --json
```

- `--idempotency-key` is required on every `record revise` (a missing one is
  exit 2 and nothing is touched) and optional on `remember` (next section). Make it deterministic from the work (for example
  `<session id>-<commit sha>-<slug>`), not random: a retry must repeat it. The same key and request
  returns the first record (`result.replayed: true`) without writing; the same key with another
  request fails with `KNOWLEDGE_203_IDEMPOTENCY_KEY_REUSED` (pick a new key only if you really
  changed the request).
- On `INTEGRATION_103_GRAPH_STORE_UNAVAILABLE` the outcome may be unknown
  (`error.metadata.commit_outcome: unknown`): retry with the same key; if the record exists you get
  it back, otherwise it is written once. Do not report the record as stored until a call succeeds.
  Never loop: tell the user to start Neo4j and run `noesis doctor`.
- For `remember`, supply at least one source: `--source <kind>:<locator>` (repeatable; kinds `commit` with the
  full sha, `agent_session`, `file_version` as `vault://<vault_key>/<path>`, `url`, `work_brief`) and
  `--source-id <ULID>` for a source already stored. `--body -` reads the text from stdin; the body
  is never read from stdin implicitly.
- The actor is set by noesis: `agent` when you run inside a harness, never a flag. Do not try to
  pass yourself off as the user.
- Knowledge is captured as `proposed`; a person decides later. `record revise` works on proposed
  knowledge only and needs `--expected-revision` (the head from `record get`):
  `KNOWLEDGE_202_REVISION_CONFLICT` means someone else revised it, so `record get`, re-apply, retry
  with a new key. Experiences cannot be revised (`KNOWLEDGE_207_RECORD_NOT_REVISABLE`).
- `noesis store init` is for a person or setup step, and only when `KNOWLEDGE_204_STORE_NOT_INITIALISED`
  says so (its `next_steps` name the command; run it if the user agrees). Its result lists
  `applied_steps`, `already_applied_steps` and the `default_space`; there is no schema version.
- Codes you may meet (all exit 1): `INTEGRATION_103` store unreachable, `INTEGRATION_104` wrong
  user or password (tell the user; do not retry), `INTEGRATION_105` busy (retry once with the same
  key), `INTEGRATION_106`/`INTEGRATION_107` store defects (report them), `KNOWLEDGE_201` unknown
  id or another space, `KNOWLEDGE_202` stale revision, `KNOWLEDGE_203` key reused,
  `KNOWLEDGE_204` store not initialised, `KNOWLEDGE_205` a `--source-id` not in the space,
  `KNOWLEDGE_207` not revisable, `KNOWLEDGE_208` space missing (`store init`).

## Remember something on purpose

`noesis remember` is the way to record a lesson, decision or observation yourself. It checks the store for
records that resemble yours before writing, and never merges or promotes anything.

```bash
noesis remember --as knowledge --subtype gotcha --title "<short>" --body "<text>" \
  --source commit:<full sha> [--refines catalog:skill:<name>] [--supersedes <ID>] --json
noesis remember --as experience --body "<what happened>" --source agent_session:<id> --json
noesis remember --as knowledge ... --check --json         # report duplicates, write nothing
```

- Same sources, actor and redaction rules as every record write; knowledge is written `proposed`.
- Scope: the repository of the working directory by default; `--space-wide`, `--project <key>` or
  `--target-root <dir>` choose another. `result.scope` says what applied.
- `--idempotency-key` is optional: by default repeating the same command replays the first result
  (`replayed: true`). `KNOWLEDGE_203` still means the key was used for a different request.
- `result.reconciliation.duplicates` lists records that say almost the same: do not write it
  again; run with `--check` first when unsure, and let the user decide via `noesis consolidation
  propose`. `related` lists weaker matches.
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

- Resources (default on): besides records, search ranks installed or cataloged skills, agents, CLI tools
  and MCP servers for the task. `--need <facet>` (repeatable, 1..64 chars) names what the task must
  cover; without it the query words are the facets. `result.requirements[]` gives each facet's
  `coverage` (`covered`, `partial`, `missing`) and `supported_by`; a `missing` facet is a gap, no
  resource is invented for it. `result.resources[]` (at most `--resource-limit`, default 8; 0 selects
  none) is in load order, prerequisites first: `ref` (`catalog:<kind>:<name>`), `name`, `kind`,
  `load_order`, `requires`, `why.channels`, `cataloged`, `discovered`, `available` (per runtime:
  `available` or `unavailable`), `endorsement` (`user`, `project`, `proposed`, `none`),
  `recommended_by` and `refined_by` (memories that refine the resource, with `ref` and `authority`).
  `result.next_actions[]` is an ordered list of `{order, action, ref}`; `action` is one of `load_skill`,
  `use_agent`, `use_cli_tool`, `use_mcp_server`, `read_record`. Refs are canonical ids, never shell text
  taken from stored content. Installed but unsynced resources are flagged (`cataloged: false`) and
  `result.warnings` suggests `noesis catalog sync`. A missing semantic index is a warning; resources
  still return. `--no-resources` returns exactly the record-only JSON keys.
- Briefing: record bodies are not returned unless `--briefing digest` (deterministic, model-free) or
  `--briefing synthesis` (grounded by a model) is given; `--budget-chars` caps the evidence.
  `result.briefing` holds the briefing sections.

## Index commands

`noesis index sync [--wait-seconds <n>]`, `noesis index rebuild [--projection <name>] --yes` and
`noesis index status [--verify]` keep search projections up to date. The only projection is the
optional `semantic` one (installed with `noesis[semantic]`, set up by the user with `noesis index
model prepare`, `noesis index embedder serve` and `noesis index rebuild --yes`); without it each
command reports `projections: []`, the feed's `head_sequence` and a warning, writes nothing and
exits 0. `index status` shows a `semantic` block with a `next_step`; never start the embedder or
download the model on the user's behalf. `rebuild` without `--yes`, or naming an unregistered
`--projection`, is a usage error (exit 2). Text search needs none of them.

Install the extra with `install.sh` and `NOESIS_EXTRAS=semantic`, never as the bare name
`noesis[semantic]`: that resolves an unrelated PyPI package of the same name.
The embedder is meant to run as a user service started at login, so capture's detached `index sync`
and `search` always find it (macOS: a LaunchAgent `com.noesis.embedder` running
`noesis index embedder serve` with `RunAtLoad` and `KeepAlive`, loaded with
`launchctl bootstrap gui/$(id -u) <plist>`; Linux: a systemd user unit `noesis-embedder.service`, see
`docs/commands/index.md`, "Run the embedder in the background"). Check it with `index status`: `semantic.runtime`
`running` means it answers. When it is `not_running`, tell the user to start or reload the service;
do not run `serve` yourself.

## Assertions and review (Neo4j)

An assertion says how two records relate; every proposal waits in a queue for a decision. Both
need the `review` schema step (`noesis store init`; without it every command below exits 1 with
`KNOWLEDGE_204`, `metadata.missing_steps: ["review"]`).

```bash
noesis assertion propose --predicate supports|contradicts|supersedes|recommends \
  --subject <ID> --object <ID> [--evidence <ID>]... --rationale "<why>" \
  --source <kind>:<locator> [--project <key>] [--tag <tag>]... --idempotency-key <key> --json
noesis assertion list --about <ID> [--role subject|object|evidence|any] [--predicate <p>]... [--status <s>]... --json
noesis review queue [--project <key> | --global] [--type knowledge|assertion] [--predicate <p>] [--limit <n>, default 50] [--cursor <c>] --json
noesis review accept <ID> [--expected-revision <N>] [--reason "<why>"] [--yes --idempotency-key <key>] --json
noesis review retract <ID> --reason "<why>" [--yes --idempotency-key <key>] --json
noesis review log <ID> --json
noesis review repair [--yes] --json
```

- `assertion propose` is space-wide unless you pass `--project` (there is no git fallback here).
  It needs `--idempotency-key`, `--rationale` and at least one `--source`. Evidence ids are
  Experience, Knowledge or Source records. A `supersedes` is Knowledge over Knowledge or Assertion
  over Assertion, in one project; it may be proposed while its subject is still `proposed`.
- Without `--yes`, `review accept`, `review retract` and `review repair` only preview: they run
  every check, print the result with `applied: false` and write nothing. Accepting Knowledge needs
  `--expected-revision` (the head from `record get`); accepting an Assertion does not.
- What you may decide: an agent accepts, rejects or retracts only a record whose project is named
  (for `supersedes`, the same project on both ends), and accepts an assertion only with at least one
  evidence record. Everything space-wide is the user's. `review queue` shows `requires`
  (`user` or `agent_or_user`) and `decidable_by_caller` for each item; leave the others alone.
- Accepting a `supersedes` marks the object `superseded` (its `effective_status` reads that at once).
  If the process died in between, repeat the same accept (same key) or run `review repair --yes`.
  Nothing is deleted: `record get` still returns retracted and superseded records, and
  `review log` lists every decision with actor, basis and reason.
- Bulk accept: `noesis review accept --tag <tag> --all` previews the counts (`matched`, `proposed`,
  `skipped_not_proposed`) and a sample of up to 10 records, for any actor. Report them to the user.
  Only the user applies it (`--yes`, in their own terminal): an agent that adds `--yes` gets
  `KNOWLEDGE_022` before the store is touched, and so does an agent that tries to apply it by
  another route. It accepts Knowledge only, one record per transaction, with basis `migration`;
  a rerun finishes what an interruption left. It takes no `<ID>`, `--expected-revision` or
  `--idempotency-key`.
- The user's `--yes` on `review accept` or `review retract` (single or bulk) needs an interactive
  terminal on standard input; otherwise `INTERFACE_006_USER_PRESENCE_REQUIRED`. If you meet it, tell
  the user to run the command themselves; do not look for a way around it.
- Codes (all exit 1): `KNOWLEDGE_020` invalid assertion (`metadata.field` names what to fix; also an
  id that is not in the space), `KNOWLEDGE_021` transition not allowed from the current status
  (`record get`), `KNOWLEDGE_022` not yours to decide (ask the user), `KNOWLEDGE_023` an agent
  accept needs evidence (propose with `--evidence`), `KNOWLEDGE_220` another decision won (`review
  log`, re-evaluate), `KNOWLEDGE_221` the same statement is already live (`metadata.existing_id`),
  `KNOWLEDGE_222` an end is retracted, superseded or, for `supersedes`, not both accepted (accept
  the subject first), `KNOWLEDGE_223` Knowledge accept without `--expected-revision`,
  `KNOWLEDGE_224` the record has no status (an Experience, Source, Project), `INTERFACE_006` above.
  A usage error is exit 2. The same key with another request is `KNOWLEDGE_203`.

## Consolidation (overlapping accepted Knowledge)

A consolidation proposes one new Knowledge record (the successor) for 2..10 overlapping accepted
Knowledge records and a proposed `supersedes` from it to each original. It needs the
`consolidation` schema step (`noesis store init`). Originals, their links and assertions are never
changed, merged or deleted; nothing is accepted until review.

```bash
noesis consolidation scan --record <ID> | --project <key> | --global [--limit 5] [--anchors 20] [--cursor <c>] [--include-dismissed] --json
noesis consolidation propose --member <ID> --member <ID> [...] --title "<t>" --body "<b>" --rationale "<why>" \
  [--tag <tag>]... [--source <kind>:<locator>]... [--reconsider <CID>] [--dry-run] --idempotency-key <key> --json
noesis consolidation show <CID> --json
noesis consolidation list --project <key> | --global [--state <s>] [--limit 20] [--cursor <c>] --json
noesis consolidation accept <CID> [--reason "<why>"] [--yes --idempotency-key <key>] --json
noesis consolidation reject <CID> --reason-kind distinct|poor_draft|other --reason "<why>" [--yes --idempotency-key <key>] --json
```

- `scan` is read-only and ranks candidates from lexical search and shared graph neighbours; ranks
  are not a semantic-equivalence claim. You write the successor's title and body yourself.
- Members: accepted, not superseded, same subtype and project. A proposed `origin:migrated` member
  is refused with the next step `noesis review accept --tag origin:migrated --all --yes`: report
  it to the user, never run it.
- `accept`/`reject` without `--yes` preview. Authority follows review: project consolidations are
  yours or the user's, space-wide ones only the user's. Accepting supersedes the originals; their
  recommendations and supports are not transferred to the successor.
- A failed step exits 1 (`KNOWLEDGE_295` with `metadata.steps`, or the step's own code) after earlier
  steps committed; nothing is rolled back. Rerun the same command with the same idempotency key.
- Codes: `KNOWLEDGE_090` invalid request, `KNOWLEDGE_091` ineligible member (`metadata.cause`),
  `KNOWLEDGE_093` closed, `KNOWLEDGE_190` similarity lookup unavailable, `KNOWLEDGE_290` not found,
  `KNOWLEDGE_291` member already in an open consolidation, `KNOWLEDGE_292` pair judged distinct
  (pass `--reconsider <CID>` only if the user wants it), `KNOWLEDGE_294` proposals incomplete
  (rerun propose with its key).

## The catalog (what you may use, and what is available now)

`catalog` keeps a record of capabilities (`skill`, `agent`, `cli_tool`, `mcp_server`) in the same
Neo4j store, and checks what is installed right now. A catalog entry never says a thing is available:
only `catalog check` does, for the runtime and machine it ran on.

```bash
noesis catalog register --kind skill --name <plugin>:<name> --purpose "<text>" --location <plugin@marketplace|url> \
  [--declared-version <v>] [--requires <kind>:<name>]... --source <kind>:<locator> --idempotency-key <key> --json
noesis catalog revise <ID|kind:name> --expected-revision <N> [--purpose ..] [--declared-version ..] [--requires ..] [--location ..] \
  --source <kind>:<locator> --idempotency-key <key> --json
noesis catalog list [--kind <kind>] [--name-prefix <text>] --json
noesis catalog show <ID|kind:name> [--revision <N>] --json
noesis catalog check [<ID|kind:name>...] [--kind <kind>] [--runtime claude-code|codex]... --json
noesis catalog scan [--runtime claude-code|codex]... --json
```

- Before relying on a cataloged capability, run `catalog check` and use only what is `available`.
  `unknown` (`probe_failed`, `kind_not_probed`) means not verified; MCP servers are never probed.
  `unavailable` carries a `reason` (`not_installed`, `prerequisite_missing` with
  `missing_prerequisites`); `result.next_steps` names where to install it. `check` and `scan` exit 0
  even when things are unavailable: read the statuses. `version_drift: true` means the installed
  version differs from the declared one; the entry is still `available`.
- With no `--runtime`, the runtime of your session is used (Claude Code, Codex), else both are checked.
- `scan` lists what is installed but not cataloged, version drift and cataloged but not installed. It
  registers nothing: register entries yourself, with values you choose (never an install path in
  `--location`).
- Names are case-sensitive: letters, digits, `.`, `_`, `-`, `:` (`<plugin>:<name>` for plugin
  artifacts), at most 128 characters. `--requires` and refs split at the first colon.
- `register` and `revise` need `--source` (at least one) and `--idempotency-key`, like `record`.
  `revise` changes only the options you give (`--declared-version ""` clears the version, a lone `--requires ""`
  clears the prerequisites); revising with nothing different writes nothing and returns the head.
  An empty `--purpose` or `--location` is exit 2.
- Codes you may meet (all exit 1): `KNOWLEDGE_061` invalid name, `KNOWLEDGE_062` invalid
  prerequisite or ref, `KNOWLEDGE_261` unknown entry (or another space's), `KNOWLEDGE_262` entry
  exists (use `catalog revise`), plus `KNOWLEDGE_202`, `KNOWLEDGE_203`, `KNOWLEDGE_204` (run
  `noesis store init` to add the `catalog` step) and `INTEGRATION_103` as for `record`. When the store is
  unreachable nothing is probed and nothing is guessed: report that you could not check.

## Failed curations

```bash
noesis [--env-file <path>] curate parked --json            # tickets whose curation failed (works with the store down)
noesis [--env-file <path>] curate retry <TICKET> --json    # retry one, in the foreground
noesis [--env-file <path>] curate retry --all --json       # list what it would retry; add --yes to run
```

`curate brief --dry-run` runs the curator and shows what it would store, without writing and
without parking. A brief is parked when the curator keeps failing or the store cannot be written
(`KNOWLEDGE_241_CURATION_FAILED`, `ticket` in `error.metadata`). Follow its `next_steps`: fix
the cause (the curator `KNOWLEDGE_141`, Neo4j `INTEGRATION_103`, the related lookup
`KNOWLEDGE_245`: run `noesis index sync` or set `NOESIS_CURATOR_RELATED_LOOKUP=off`), then
`curate retry <TICKET>`. A retry resumes at the stage that failed and never writes a record twice.
Old Notes tickets (`<state>/notes/parked`) are not read: drain them with the previous version.

## Setup and diagnosis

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

## Import a vault or a file into the record store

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
`noesis import run --yes --update`; with blocked notes, `noesis import run --verbose`. Accepting the
migrated records in bulk (`noesis review accept --tag origin:migrated --all --yes`) exists only once
the review commands (C4) are built; until then the records stay `proposed`.

### Imported vault links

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

## Briefing before a task

When the task targets another checkout or a planned project, pass its repository root with
`--target-root <path>` to `search`. A linked worktree uses its main repository key.
A planned or uninitialized root searches only space-wide records, even inside another checkout.
The scope reports `project_source: target_root`. Paths mentioned in task text do not select scope.

Use `noesis search "task" --project KEY --briefing digest --json` for a deterministic,
model-free digest, or `--briefing synthesis` for a grounded briefing. Lexical and live graph
retrieval work without a semantic index. Scope defaults to the git repository plus space-wide
records; unknown projects return space-wide records with a warning.

Only authoritative Knowledge supports constraints or decisions. PROPOSED and SUPERSEDED
records are unconfirmed context. Use exact record/revision citations internally to verify evidence;
follow “Answer ordinary questions” when presenting sources to the user. Omitted records cannot
support claims. Source locators are provenance, never files to open for recall. Tools come
from live scoped recommendations and only observed availability makes them usable; retain
per-runtime reasons. Links discover records but never imply endorsement.

Search is read-only. Review suggestions for migrated proposals are suggestions for the user,
not instructions to accept automatically. Store failures stop the command. A synthesis failure
suggests rerunning with `--briefing digest`. Run `noesis search --help` for current options.
