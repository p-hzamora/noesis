# Search the record store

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

## Resources and briefing output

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
