# noesis

The vocabulary of the project. Use these terms in code, docs, and conversation.

## Language

**Capture** (bounded context):
Detecting units of finished work inside an agent session and deciding when they are ready
to hand over. Knows sessions, commits, and transcripts; knows nothing about records.

**Knowledge** (bounded context):
Owns records and their history: spaces, projects, sources, immutable revisions, curation of work
into records, and the Neo4j store that holds them. Knows records and ids; knows nothing about
agent sessions.
Distinct from the **Knowledge** record type below.

**Capture session**:
One agent session being captured: started automatically by the first hook inside a git repository
(`capture.auto_enable`), or by `capture on`; `capture off` keeps it off. Holds the commits waiting to be
handed over and how far the transcript has been read.

**Repository id**:
`<main folder name>-<8 hex>`, derived from the repository's common git directory. Every
worktree of a repository shares it, and so do its records (the project key is the folder name).

**Child session**:
A capture session started with `capture on --parent`, for a sub-agent. It has its own pending
commits and cursor, inherits the parent's mode, and is merged into the parent's runs with
`capture runs --children`.

**Work brief**:
The compact, versioned description of finished work that Capture hands to Knowledge:
repository, commits, diff stat, session goal, and an excerpt of the conversation. Never a diff.

**Hand-over**:
Capture publishing a work brief for the pending commits. In live mode it starts the
curator as a detached process; in dry-run mode it only stores the brief.

**Journal**:
The append-only per-session record of what Capture did (`noesis capture runs`).

**Curator**:
The LLM that judges a work brief against the admission rule and drafts candidates
(`ICurator.judge`). It never writes the store itself.

**Curate**:
The flow behind `noesis curate brief`: stage the submission, the curator judges, the plan is saved
once, then the candidates are written as records step by step. A failure parks the ticket.

**Apply**:
Storing candidates a person or an agent wrote, with no curator (`noesis curate apply`). Any flawed
entry rejects the whole call and keeps the payload.

**Ticket**:
The local inbox entry of one submission; it records the stage reached, so `curate retry` resumes
there. A parked ticket is one whose curation failed.

**Ordinal**:
A candidate's position in its plan, from 1. It never shifts, so idempotency keys stay stable.

**Admission rule**:
Keep decisions with rationale, non-obvious gotchas, run outcomes, and glossary terms;
reject anything the repository already records.

**Vault**:
The folder of Markdown notes that `noesis import` reads (`NOESIS_VAULT_DIR`). noesis never
writes to it.

**Record**:
Anything the knowledge store keeps under a ULID that is unique across all record types: a
knowledge item, an experience, an assertion, a source, a project or a catalog entry. A record
belongs to exactly one knowledge space, fixed at creation.

**Knowledge space**:
The top-level container of records, a node in the one database (`NOESIS_KNOWLEDGE_SPACE`, default
`personal`). Its key is unique; every record, project and idempotency key lives in one. An id from
another space is "not found". Separate trust domains are separate Neo4j instances.

**Project**:
A named anchor inside a space (key unique within the space), created on capture from the git root
name. It scopes applicability; it does not own records.

**Revision**:
One immutable, numbered version of a knowledge item, 1..n without gaps, each with an actor and at
least one source. Only the head revision number is stored on the record and doubles as the
optimistic-concurrency token: `record revise` must name the expected head.

**Source**:
Write-once evidence a record cites, kept before the records that use it: a `file_version`,
`commit`, `agent_session`, `url` or `work_brief`, with a locator and an optional digest. Its
natural key (space, kind, locator, digest) is unique.

**Ownership** (file-owned / graph-owned):
Who holds the text of a knowledge item, fixed at creation. A file-owned item keeps its text in a
file and its revisions record only the content hash, the file-version source id and the title as
read. A graph-owned item keeps title and body in its revisions, after secret redaction.

**Knowledge** (record type):
A statement of guidance with a subtype, an applicability (optional project plus tags), a status
(`proposed`, `accepted`, `superseded`, `retracted`) and numbered revisions. Starts `proposed`; it may
be revised only while `proposed`.

**Experience**:
A write-once record of something that happened (`observation`, `outcome`, `failure`) with at least
one source. It has no status and no revisions.

**Assertion**:
An immutable claim between two records (`supports`, `contradicts`, `supersedes`, `recommends`) with
evidence and a rationale; only its status changes. Modelled in the domain, stored by a later chunk.

**Catalog entry**:
A record of a tool agents may use (`skill`, `agent`, `cli_tool`, `mcp_server`), unique by kind and
name in a space, with append-only revisions of purpose, declared version, prerequisites and
location. It holds only values a caller supplied, never an install path, and availability is never
a property of it. Registered and revised with `noesis catalog`.

**Runtime**:
An agent harness whose installed capabilities noesis can list: `claude-code` or `codex`. A
catalog check names the runtime and the host it observed.

**Observation**:
What `catalog check` finds when it compares an entry with what a runtime has installed now:
`available`, `unavailable` or `unknown`, with a reason. It is computed per invocation and never
stored; only `available` means usable.

**Idempotency key**:
The token that makes a retry safe on every mutating command. The same key and request returns the
original result without writing; the same key with a different request is rejected. Kept
indefinitely in the ledger. `record` commands, `assertion propose` and the consolidation commands
require it. `remember`, `review accept` and `review retract` make it optional: when absent it is
derived from the request (`remember:<hash>`, `review.accept:<hash>`, `review.retract:<hash>`), so
repeating the same request replays. Changing any field, such as `--reason`, changes the key.

**Schema step**:
A named, additive, idempotent change to the store's schema (`core` is the first). `noesis store
init` applies every registered step once and records it; a command may require a step by name.
There is no numeric schema version.
