---
title: Search resources and briefing output
load_when: Reading ranked resources, requirement coverage or the briefing in `noesis search` results
---

# Search resources and briefing output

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
