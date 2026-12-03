---
title: Briefing before a task
load_when: Gathering recorded evidence before a task, or searching for another or planned project
---

# Briefing before a task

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
