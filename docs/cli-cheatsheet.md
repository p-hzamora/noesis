# Noesis CLI cheat sheet

## Everyday commands

| When you want to… | Run |
|---|---|
| Find an earlier project decision and read its evidence | `noesis search "why did we choose Neo4j?" --briefing digest --no-resources` |
| Inspect the exact revision cited in an answer | `noesis record get RECORD_ID --revision 2` |
| Preview a memory before saving it | `noesis remember --as knowledge --subtype decision --title "Use Neo4j" --body "Store project decisions in the graph." --source "commit:$(git rev-parse HEAD)" --check` |
| Check whether Claude’s hooks are installed | `noesis integrate claude-code status` |
| Enable commit capture inside a Claude Code skill | `noesis capture on --session "${CLAUDE_SESSION_ID}"` |
| See whether a commit batch reached the curator | `noesis capture runs --session SESSION_ID` |
| Check whether your last commit was captured, from any terminal | `noesis capture runs --limit 5` |
| Find proposed knowledge awaiting review | `noesis review queue --type knowledge` |
| Accept several proposed records at once | `noesis review accept ID@REV ID@REV --yes` |
| Preview which proposed knowledge noesis would accept itself | `noesis review auto-approve --project KEY` (add `--yes` to apply) |

Run project commands from the relevant Git checkout. For capture, use the session ID printed by `capture on`. Claude’s hooks collect eligible commits into a work brief. In live mode, the curator decides what to keep. In dry-run mode, the journal shows the brief without running the curator.

## Reading the reference

- Put the global config override before the command, as in `noesis --env-file ./profile.env doctor`. Run `noesis --version` for the installed version.
- Add `--help` at any level. Every command below except `hook claude-code` accepts `--json` for machine-readable output. The hook reads an event from stdin and exits silently.
- Replace uppercase placeholders with your values. Brackets mark optional positional arguments and an ellipsis marks multiple values. Repeat a flag marked *repeatable* once per value.
- Exit codes are `0` for success, `1` for an operation failure, and `2` for invalid usage.

## Jump to a task

- [Find and remember](#find-and-remember)
- [Capture commits in Claude Code](#capture-commits-in-claude-code)
- [Curate a batch of work](#curate-a-batch-of-work)
- [Review knowledge and assertions](#review-knowledge-and-assertions)
- [Discover skills, agents and tools](#discover-skills-agents-and-tools)
- [Maintain search indexes](#maintain-search-indexes)
- [Import notes](#import-notes)
- [Consolidate overlapping knowledge](#consolidate-overlapping-knowledge)
- [Set up and diagnose Noesis](#set-up-and-diagnose-noesis)

## Find and remember

### `noesis search QUERY`

Find what to consult for a task: records, skills, agents and tools, with coverage and order.

| Argument or flag | Meaning |
|---|---|
| `QUERY` | What to look for. (required) |
| `--target-root TARGET_ROOT` | Root of the existing or planned target repository. |
| `--project PROJECT` | Project key (default: the name of the git repository of the working directory). |
| `--all-projects` | Search every project (not with --project). |
| `--tag TAG` | Only records with this tag (repeatable). |
| `--type knowledge\|experience` | Only this record type (repeatable; default both). |
| `--status STATUS` | Only this status (repeatable; default all but retracted). |
| `--need NEED` | A facet the task needs, 1 to 64 characters (repeatable); default: query terms. |
| `--runtime RUNTIME` | claude-code or codex (repeatable); default: your session. |
| `--limit LIMIT` | Most record hits to return (1 to 50). (default 10) |
| `--resource-limit RESOURCE_LIMIT` | Most resources to select before their prerequisites (0 to 20). (default 8) |
| `--no-resources` | Records only: skip skills, agents and tools. |
| `--briefing none\|digest\|synthesis` | none (default), digest (no model) or synthesis (a model summarises the records). |
| `--budget-chars BUDGET_CHARS` | Evidence budget of the briefing, in characters. |
| `--include-stale` | Also list hits at an old revision. |
| `--require-semantic` | Fail unless a semantic index can answer. |
| `--semantic` | Use semantic search in per-call mode (loads the model in this process). |

### `noesis remember`

Remember knowledge (proposed) or an experience; at least one source is required.

Supply a body and at least one source. Knowledge also requires a title and subtype. Choose at most one scope override. Remove `--check` to save.

| Argument or flag | Meaning |
|---|---|
| `--as knowledge\|experience` | What to remember: knowledge (a proposal) or experience. (required) |
| `--title TITLE` | Knowledge: short title. |
| `--body BODY` | The text; `-` reads it from stdin. |
| `--subtype SUBTYPE` | Knowledge: a slug such as `decision` or `gotcha` (required). Experience: observation, outcome or failure (default observation). |
| `--source SOURCE` | A source as &lt;kind&gt;:&lt;locator&gt; (repeatable). Kinds: file_version, commit, agent_session, url, work_brief, manifest. |
| `--source-id SOURCE_ID` | Id of a source already in the store, cited as is (repeatable). |
| `--project PROJECT` | Project key (default: the git repository of the working directory). |
| `--target-root TARGET_ROOT` | Anchor it to the repository at this root instead of the working directory. |
| `--space-wide` | Apply to the whole space, not one project. |
| `--tag TAG` | Knowledge: a tag (repeatable). |
| `--refines REFINES` | Propose that this refines a knowledge record or catalog entry: an id, `record:<id>` or `catalog:<kind>:<name>` (repeatable). |
| `--supersedes SUPERSEDES` | Knowledge: id of the knowledge this should supersede (proposed; the old record is unchanged until a review accepts). |
| `--occurred OCCURRED` | Experience: when it happened (ISO 8601; default now). |
| `--session SESSION` | Experience: harness session id. |
| `--environment ENVIRONMENT` | Experience: where it happened. |
| `--idempotency-key IDEMPOTENCY_KEY` | Key of this request (default: derived from the request, so a repeat replays). Rerun with the same key to complete assertions that failed. |
| `--check` | Report duplicates and related records and write nothing. |

### `noesis record get RECORD_ID`

Read a record of the active space, at its head or at one revision.

| Argument or flag | Meaning |
|---|---|
| `RECORD_ID` | Id of the record. (required) |
| `--revision REVISION` | Show this revision (default: the head). |

### `noesis record revise RECORD_ID`

Append a revision to proposed knowledge; what you leave out stays as it was.

| Argument or flag | Meaning |
|---|---|
| `RECORD_ID` | Id of the knowledge to revise. (required) |
| `--expected-revision EXPECTED_REVISION` | The head revision your change is based on (see `record get`). (required) |
| `--idempotency-key IDEMPOTENCY_KEY` | Deterministic key of this request (required). Retrying with the same key and request returns the first result without writing again. (required) |
| `--title TITLE` | New title. |
| `--body BODY` | The text; `-` reads it from stdin. |
| `--source SOURCE` | A source as &lt;kind&gt;:&lt;locator&gt; (repeatable). Kinds: file_version, commit, agent_session, url, work_brief, manifest. |
| `--source-id SOURCE_ID` | Id of a source already in the store, cited as is (repeatable). |

## Capture commits in Claude Code

### `noesis integrate claude-code status`

Show which noesis hooks are registered.

| Argument or flag | Meaning |
|---|---|
| `--settings SETTINGS` | Claude Code settings file (default: $CLAUDE_CONFIG_DIR/settings.json or ~/.claude/settings.json). |

### `noesis integrate claude-code install`

Add noesis hooks (PostToolUse git commit, Stop, SessionEnd); other hooks are kept.

| Argument or flag | Meaning |
|---|---|
| `--settings SETTINGS` | Claude Code settings file (default: $CLAUDE_CONFIG_DIR/settings.json or ~/.claude/settings.json). |
| `--command COMMAND` | Hook command to register (default: detected). |
| `--yes` | Write the change (without it, only preview the diff). |

### `noesis integrate claude-code uninstall`

Remove every noesis hook; other hooks are kept.

| Argument or flag | Meaning |
|---|---|
| `--settings SETTINGS` | Claude Code settings file (default: $CLAUDE_CONFIG_DIR/settings.json or ~/.claude/settings.json). |
| `--yes` | Write the change (without it, only preview the diff). |

### `noesis capture on`

Switch capture on for a session (a repeat call keeps pending work and changes nothing).

| Argument or flag | Meaning |
|---|---|
| `--session SESSION` | Agent session id (in Claude Code skills: ${CLAUDE_SESSION_ID}). Omit it when the harness exposes its own (NOESIS_SESSION_ID, Codex); `capture on` then prints the id to pass back. |
| `--parent PARENT` | Session that started this one as a sub-agent: it gets its own state, inherits the parent's mode, and shows up in `capture runs --children`. |
| `--mode live\|dry-run` | live: curate into the knowledge store; dry-run: only store briefs. Default: keep the session's mode (live for a new one). |

### `noesis capture status`

Show whether capture is on and what is pending.

| Argument or flag | Meaning |
|---|---|
| `--session SESSION` | Agent session id (in Claude Code skills: ${CLAUDE_SESSION_ID}). Omit it when the harness exposes its own (NOESIS_SESSION_ID, Codex); `capture on` then prints the id to pass back. |

### `noesis capture runs`

Show the session journal: marks, hand-overs, skips, and curation results. With no --session and no ambient session id, show the most recent entries of every session instead, newest first.

| Argument or flag | Meaning |
|---|---|
| `--session SESSION` | Agent session id (in Claude Code skills: ${CLAUDE_SESSION_ID}). Omit it when the harness exposes its own (NOESIS_SESSION_ID, Codex); `capture on` then prints the id to pass back. |
| `--limit LIMIT` | Most recent entries. (default 50) |
| `--children` | Also show the runs of the sub-agent sessions. |

### `noesis capture off`

Switch capture off for a session (pending work is kept).

| Argument or flag | Meaning |
|---|---|
| `--session SESSION` | Agent session id (in Claude Code skills: ${CLAUDE_SESSION_ID}). Omit it when the harness exposes its own (NOESIS_SESSION_ID, Codex); `capture on` then prints the id to pass back. |

### `noesis hook claude-code`

Handle one Claude Code hook event (PostToolUse git commit, Stop, SessionEnd).

Claude invokes this command for Bash post-tool events, turn stops and session ends.

## Curate a batch of work

### `noesis curate brief`

Ask the curator what in a work brief is worth keeping, then store it as records.

Use `--dry-run` to see the curator’s decisions before storing them.

| Argument or flag | Meaning |
|---|---|
| `--brief-file BRIEF_FILE` | Work-brief JSON file. (required) |
| `--max-attempts MAX_ATTEMPTS` | Curator runs before giving up. (default 2) |
| `--park / --no-park` | Park the brief when the curator keeps failing. |
| `--no-related` | Do not look up related records (the curator gets none). |
| `--dry-run` | Judge and show the outcomes; write and park nothing. |

### `noesis curate apply`

Store candidates you wrote as records, without calling the curator.

| Argument or flag | Meaning |
|---|---|
| `--decisions-file DECISIONS_FILE` | JSON file with {"candidates": [...]} (the curator's entry shape); `-` reads stdin. (required) |
| `--session SESSION` | Session id recorded as a source (default: the session of the running harness). |
| `--commit COMMIT` | Commit SHA the records come from (repeatable). |
| `--dry-run` | Show the outcomes; write and keep nothing. |

### `noesis curate parked`

List submissions whose curation failed and wait for `retry`, oldest first.

### `noesis curate retry [TICKET]`

Retry a parked curation from the stage it failed at.

| Argument or flag | Meaning |
|---|---|
| `TICKET` | Ticket from `noesis curate parked`. |
| `--all` | Retry every parked ticket (needs --yes to run). |
| `--yes` | With --all: run the retries instead of listing them. |

## Review knowledge and assertions

### `noesis assertion propose`

Propose an assertion (status proposed); at least one source is required.

| Argument or flag | Meaning |
|---|---|
| `--predicate supports\|contradicts\|supersedes\|recommends\|refines` | How the subject relates to the object. (required) |
| `--subject SUBJECT` | Id of the subject record. (required) |
| `--object OBJECT` | Id of the object record. (required) |
| `--rationale RATIONALE` | Why the assertion holds. (required) |
| `--idempotency-key IDEMPOTENCY_KEY` | Deterministic key of this request (required). Retrying with the same key and request returns the first result without writing again. (required) |
| `--evidence EVIDENCE` | Id of a record that evidences it (repeatable). |
| `--project PROJECT` | Project key it applies to (default: space-wide; no git fallback here). |
| `--tag TAG` | A tag (repeatable). |
| `--source SOURCE` | A source as &lt;kind&gt;:&lt;locator&gt; (repeatable). Kinds: file_version, commit, agent_session, url, work_brief, manifest. |
| `--source-id SOURCE_ID` | Id of a source already in the store, cited as is (repeatable). |

### `noesis assertion list`

List the assertions about a record, ascending id, with the state of both ends.

| Argument or flag | Meaning |
|---|---|
| `--about ABOUT` | Id of the record to list assertions about. (required) |
| `--role subject\|object\|evidence\|any` | The part the record plays: subject, object, evidence, any. (default any) |
| `--predicate supports\|contradicts\|supersedes\|recommends\|refines` | Keep this predicate (repeatable). |
| `--status proposed\|accepted\|superseded\|retracted` | Keep this stored status (repeatable). |

### `noesis review queue`

List proposed knowledge and assertions, ascending id, and who may decide each. Text output prints `ID@REV` for knowledge (paste it into `review accept`) and a bare `ID` for assertions; JSON items carry `head_revision`.

| Argument or flag | Meaning |
|---|---|
| `--project PROJECT` | This project's items plus the space-wide ones. |
| `--global` | Only space-wide items. |
| `--type knowledge\|assertion` | Only knowledge or only assertions. |
| `--predicate supports\|contradicts\|supersedes\|recommends\|refines` | Only assertions with this predicate. |
| `--limit LIMIT` | Page size (a positive integer). (default 50) |
| `--cursor CURSOR` | The previous page's next_cursor. |

### `noesis review accept [ID[@REV]]...`

Accept proposed records (ID@REV ...), or (--tag T --all) every proposed record with a tag.

Records are decided in the order given, each on its own; `--reason` applies to all. If any fails the exit code is 1 and the error lists every record's outcome. A retry of the same request replays, so it never decides twice. JSON success is always a list: `result: {applied, counts, items}`. A preview of a `supersedes` assertion together with its still-proposed subject fails in the preview, because nothing is applied yet. Without `--yes` nothing is written.

| Argument or flag | Meaning |
|---|---|
| `ID[@REV]` | Knowledge or assertion to accept; knowledge needs the head revision: `ID@REV`. Repeatable. |
| `--expected-revision EXPECTED_REVISION` | One knowledge record: the head revision you judged (same as ID@REV). |
| `--reason REASON` | Why; stored on the decision. |
| `--yes` | Apply the decision (without it, only preview it). |
| `--idempotency-key IDEMPOTENCY_KEY` | One record: key of this decision (default: derived from the request). |
| `--tag TAG` | Bulk accept: every proposed knowledge record with this tag. |
| `--all` | Bulk accept: confirms the whole tag. |

### `noesis review auto-approve`

Accept the clean proposed knowledge: no duplicate, conflict or doubt about its origin. Without `--yes` it previews.

| Argument or flag | Meaning |
|---|---|
| `--project PROJECT` | Only this project's records (space-wide ones are skipped). |
| `--limit LIMIT` | Most records judged per run. (default 50) |
| `--cursor CURSOR` | The previous run's next_cursor. |
| `--dry-run` | Preview explicitly (the default; excludes --yes). |
| `--yes` | Apply the decision (without it, only preview it). |

### `noesis review retract RECORD_ID`

Reject a proposed record or retract an accepted one; nothing is deleted.

| Argument or flag | Meaning |
|---|---|
| `RECORD_ID` | Id of the knowledge or assertion. (required) |
| `--reason REASON` | Why (required; stored). (required) |
| `--yes` | Apply the decision (without it, only preview it). |
| `--idempotency-key IDEMPOTENCY_KEY` | Key of this decision (default: derived from the request). |

### `noesis review log RECORD_ID`

Show the decisions taken on a record, ordered by sequence.

| Argument or flag | Meaning |
|---|---|
| `RECORD_ID` | Id of the record. (required) |

### `noesis review repair`

Run every supersession effect that is still pending (a crash can leave one behind).

| Argument or flag | Meaning |
|---|---|
| `--yes` | Apply the decision (without it, only preview it). |

## Discover skills, agents and tools

### `noesis catalog list`

List the catalog entries of the active space.

| Argument or flag | Meaning |
|---|---|
| `--kind skill\|agent\|cli_tool\|mcp_server` | Only entries of this kind. |
| `--name-prefix NAME_PREFIX` | Only names starting with this. |

### `noesis catalog show REF`

Show one entry with the content and provenance of one revision.

| Argument or flag | Meaning |
|---|---|
| `REF` | An entry id, or &lt;kind&gt;:&lt;name&gt;. (required) |
| `--revision REVISION` | Show this revision (default: the head). |

### `noesis catalog check [REFS...]`

Check what is available now, per runtime; unavailable entries are data (exit 0).

| Argument or flag | Meaning |
|---|---|
| `REFS...` | Entries to check, as ids or &lt;kind&gt;:&lt;name&gt; (default: every entry). |
| `--kind skill\|agent\|cli_tool\|mcp_server` | Only entries of this kind. |
| `--runtime RUNTIME` | A runtime to look at (repeatable): claude-code, codex. Default: the runtime of this session, else all of them. |

### `noesis catalog scan`

List what is installed but not cataloged, version drift, and cataloged but not installed.

| Argument or flag | Meaning |
|---|---|
| `--runtime RUNTIME` | A runtime to look at (repeatable): claude-code, codex. Default: the runtime of this session, else all of them. |

### `noesis catalog sync`

Register and revise entries for installed skills and agents; never deletes.

| Argument or flag | Meaning |
|---|---|
| `--runtime RUNTIME` | A runtime to look at (repeatable): claude-code, codex. Default: the runtime of this session, else all of them. |
| `--dry-run` | Report what would change without writing. |

### `noesis catalog register`

Register a capability with explicit values; it says nothing about availability.

| Argument or flag | Meaning |
|---|---|
| `--kind skill\|agent\|cli_tool\|mcp_server` | What it is. (required) |
| `--name NAME` | Its name: the executable for a CLI tool, &lt;plugin&gt;:&lt;name&gt; for plugin artifacts. (required) |
| `--purpose PURPOSE` | What it is for. (required) |
| `--location LOCATION` | Where its definition is version-controlled (URL, repository path or plugin@marketplace); never an install path. (required) |
| `--source SOURCE` | A source as &lt;kind&gt;:&lt;locator&gt; (repeatable). Kinds: file_version, commit, agent_session, url, work_brief, manifest. (required) |
| `--idempotency-key IDEMPOTENCY_KEY` | Deterministic key of this request (required). Retrying with the same key and request returns the first result without writing again. (required) |
| `--declared-version DECLARED_VERSION` | The declared version. |
| `--requires REQUIRES` | A prerequisite as &lt;kind&gt;:&lt;name&gt; (repeatable). |

### `noesis catalog revise REF`

Append a revision; what you leave out stays as it was, and a no-op writes nothing.

| Argument or flag | Meaning |
|---|---|
| `REF` | An entry id, or &lt;kind&gt;:&lt;name&gt;. (required) |
| `--expected-revision EXPECTED_REVISION` | The head revision your change is based on (see `catalog show`). (required) |
| `--idempotency-key IDEMPOTENCY_KEY` | Deterministic key of this request (required). Retrying with the same key and request returns the first result without writing again. (required) |
| `--source SOURCE` | A source as &lt;kind&gt;:&lt;locator&gt; (repeatable). Kinds: file_version, commit, agent_session, url, work_brief, manifest. |
| `--purpose PURPOSE` | New purpose. |
| `--declared-version DECLARED_VERSION` | New declared version; an empty value clears it. |
| `--requires REQUIRES` | Prerequisites as &lt;kind&gt;:&lt;name&gt; (repeatable), replacing the whole list; a single empty value clears it. |
| `--location LOCATION` | New location. |

## Maintain search indexes

### `noesis index status`

Report each projection's cursor, lag and profile (and divergences with --verify).

| Argument or flag | Meaning |
|---|---|
| `--verify` | Compare every record with the projections (slower). |

### `noesis index sync`

Apply the changes since each projection's cursor (nothing to do with no projection).

| Argument or flag | Meaning |
|---|---|
| `--wait-seconds WAIT_SECONDS` | How long to wait for another sync to finish. (default 0) |

### `noesis index rebuild`

Clear and refill the projections from the records, then catch up.

| Argument or flag | Meaning |
|---|---|
| `--projection PROJECTION` | Rebuild only this projection. |
| `--yes` | Confirm the rebuild (it clears and refills projections). |

### `noesis index model prepare`

Download, verify and cache the pinned bge-small-en-v1.5 artifact (English only).

### `noesis index embedder serve`

Load the model once and serve embeddings on a private socket until interrupted.

## Import notes

### `noesis import run`

Preview (default) or apply (`--yes`) the import of every note of NOESIS_VAULT_DIR.

| Argument or flag | Meaning |
|---|---|
| `--yes` | Apply the import (without it, only preview). |
| `--update` | Revise or supersede records whose note changed since the last run. |
| `--strict` | Refuse the run, writing nothing, if any note is blocked. |
| `--verbose` | List every note with its outcome. |

### `noesis import file PATH`

Register one file as a proposed record; running it again on the same file is safe.

| Argument or flag | Meaning |
|---|---|
| `PATH` | The file to register; it is only read. (required) |
| `--title TITLE` | Title of the record. |
| `--subtype SUBTYPE` | Subtype slug (default: the header kind, else note). |
| `--project PROJECT` | Project key (default: from the header, else none). |
| `--tag TAG` | A tag (repeatable). |
| `--dry-run` | Show what would happen without writing. |

## Consolidate overlapping knowledge

### `noesis consolidation scan`

Rank accepted records that may overlap; nothing is written and ranks are not scores.

| Argument or flag | Meaning |
|---|---|
| `--record RECORD` | Scan around this accepted record. |
| `--project PROJECT` | Scan this project's accepted knowledge. |
| `--global` | Scan the space-wide accepted knowledge. |
| `--limit LIMIT` | Most similar records per anchor. (default 5) |
| `--anchors ANCHORS` | Most anchors per page. (default 20) |
| `--cursor CURSOR` | The previous page's next_cursor. |
| `--include-dismissed` | Label, instead of hide, pairs judged distinct before. |

### `noesis consolidation propose`

Propose a new successor and one proposed `supersedes` for each original; accepts nothing.

| Argument or flag | Meaning |
|---|---|
| `--member MEMBER` | An original (2 to 10; repeatable). |
| `--title TITLE` | The successor's title. |
| `--body BODY` | The text; `-` reads it from stdin. |
| `--rationale RATIONALE` | Why the originals overlap. |
| `--tag TAG` | A tag of the successor (repeatable). |
| `--source SOURCE` | A source as &lt;kind&gt;:&lt;locator&gt; (repeatable). Kinds: file_version, commit, agent_session, url, work_brief, manifest. |
| `--source-id SOURCE_ID` | Id of a source already in the store, cited as is (repeatable). |
| `--reconsider RECONSIDER` | The distinct dismissal to override, when asked. |
| `--dry-run` | Validate and show the plan; write nothing. |
| `--idempotency-key IDEMPOTENCY_KEY` | Deterministic key of this request (required to apply). The same key resumes an interrupted run. |

### `noesis consolidation list`

List consolidations of one project or of the space-wide records, ascending id.

| Argument or flag | Meaning |
|---|---|
| `--project PROJECT` | This project's consolidations. |
| `--global` | The space-wide consolidations. |
| `--state opened\|materialised\|acceptance_started\|dismissed` | Only this state. |
| `--limit LIMIT` | Page size. (default 20) |
| `--cursor CURSOR` | The previous page's next_cursor. |

### `noesis consolidation show CONSOLIDATION_ID`

Show a consolidation: its originals, proposals, derived progress and who may decide it.

| Argument or flag | Meaning |
|---|---|
| `CONSOLIDATION_ID` | Id of the consolidation. (required) |

### `noesis consolidation accept CONSOLIDATION_ID`

Accept the successor, then each `supersedes`; the originals are superseded, never deleted.

| Argument or flag | Meaning |
|---|---|
| `CONSOLIDATION_ID` | Id of the consolidation. (required) |
| `--reason REASON` | Why; stored on each decision. |
| `--yes` | Apply the decision (without it, only preview it). |
| `--idempotency-key IDEMPOTENCY_KEY` | Deterministic key of this request (required to apply). The same key resumes an interrupted run. |

### `noesis consolidation reject CONSOLIDATION_ID`

Dismiss a consolidation and retract what it proposed; originals are never touched.

| Argument or flag | Meaning |
|---|---|
| `CONSOLIDATION_ID` | Id of the consolidation. (required) |
| `--reason-kind distinct\|poor_draft\|other` | distinct: remember the pair as different; poor_draft, other: do not. (required) |
| `--reason REASON` | Why (required; stored). (required) |
| `--yes` | Apply the decision (without it, only preview it). |
| `--idempotency-key IDEMPOTENCY_KEY` | Deterministic key of this request (required to apply). The same key resumes an interrupted run. |

## Set up and diagnose Noesis

### `noesis config init`

Write a commented configuration file to ~/.config/noesis/.env (or --env-file).

| Argument or flag | Meaning |
|---|---|
| `--vault-dir VAULT_DIR` | Vault folder read by `import run` (writes NOESIS_VAULT_DIR). |
| `--force` | Overwrite an existing file. |

### `noesis config show`

Print the effective settings and the file they were read from.

### `noesis store init`

Apply the schema steps and create the default space; running it again changes nothing.

### `noesis doctor`

Check configuration, folders, and required executables; exit 1 if anything fails.

### `noesis update check`

Compare the checkout, or the git install (`install.sh`), noesis runs from with its origin; exit 0 for every verdict.

### `noesis skills list`

List the guides this noesis version ships, with their references.

### `noesis skills get NAME`

Print a guide (what an agent reads before using noesis), or one of its references.

| Argument or flag | Meaning |
|---|---|
| `NAME` | Guide name, e.g. `noesis`. (required) |
| `--reference REFERENCE` | Reference to load, by the name the guide's References table shows (e.g. `capture`); omit for the guide. |
