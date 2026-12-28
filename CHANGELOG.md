# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Breaking (JSON):** `noesis review accept --json` now always returns a list:
  `result: {applied, counts: {requested, accepted, failed}, items: [...]}`, also for one id. Each
  item holds the fields a single accept returned before (plus `outcome`). Scripts that read
  `result.status`, `result.basis` and the like must read `result.items[0]` instead. Bulk
  `--tag T --all` output is unchanged.
- `review accept` takes several ids (`ID@REV`, bare `ID` for assertions), decided in order, each in
  its own transaction. If any fails the exit code is 1 and `error.code` is
  `KNOWLEDGE_297_REVIEW_ACCEPT_INCOMPLETE`, with every record's outcome in `error.metadata`; with
  one id the original error and code are unchanged. A store-wide failure stops the run and reports
  what was accepted before it.
- `--idempotency-key` is optional on `review accept` and `review retract`: when absent it is derived
  from the request (`review.accept:<hash>`, `review.retract:<hash>`), so a retry replays. A
  different `--reason` is a different request. Consolidation and `assertion propose` still require it.
- `review queue` prints `ID@REV` for knowledge and a bare `ID` for assertions; JSON items gain
  `head_revision` (null for assertions).
- In text mode, an error whose metadata lists records shows each one on its own `name=value` line.

## [0.2.0] - 2026-12-11

### Changed

- Capture is state-based and on by default. Installing the hooks is the opt-in: the first hook of
  a session inside a git repository creates a live session (`capture.auto_enable`, env
  `NOESIS_CAPTURE_AUTO_ENABLE`, default true; `capture off` keeps a session off). At each
  Stop/SessionEnd hook noesis records every commit in `baseline..HEAD`, whatever tool created it;
  the `git commit*` hook is only a fast path. Ranges follow first parents, skip merges and cap at 50 commits. Commits are
  stored with subject, stat, patch-id, branch and repo; history rewrites are reconciled first and
  journaled as `history_rewritten`, and a baseline git cannot resolve is held. `capture off` on a
  new session persists a disabled one. Provenance resolution (`reachable | rewritten | gone`) is a
  documented follow-up (see ADR-0009). `capture on` remains for
  `--mode dry-run`, `--parent` and forcing a session on.
- `install.sh` installs with uv only, on Python 3.14 (`>=3.14` picked 3.15, where `noesis[semantic]`
  has no onnxruntime wheels). When uv is not on `PATH` it says so and downloads a private copy into
  `~/.local/share/noesis/uv` (no `PATH` or profile change); `--uninstall` removes it. It runs
  `skills install` and, on `--uninstall`, `skills uninstall`; a skill folder linked by
  `npx skills add` is left alone (the script reports `skills status`). `NOESIS_EXTRAS=semantic` installs the
  extra. The pipx and venv installers and `NOESIS_INSTALLER` / `NOESIS_BIN_DIR` are gone.
- `next_steps` no longer print raw `uv` commands: `update check` suggests `<checkout>/install.sh`,
  a missing config template and the semantic setup suggest `install.sh`.

### Removed

- `noesis recall` and `noesis record capture`, in favour of `noesis search` and `noesis remember`.

### Fixed

- Recall resolves, merges and cites notes by stable ID, preserving different records with
  identical relative paths across sources and rejecting mismatched content. JSON adds
  `entries[].id` and verified `source_ids` alongside existing paths. Ambiguous legacy path
  citations are set aside; renamed local notes can resolve by their unchanged ID.
- Make configuration validation narrow optional settings for strict type checking; isolate
  capture tests from ambient Codex session identifiers.

### Added

- Codex support: `noesis integrate codex install|uninstall|status` and `noesis hook codex` capture
  Codex sessions (see ADR-0010). Codex runs the hooks only after you trust them with `/hooks`.
- `NOESIS_CURATOR_AGENT` (`claude`, the default, or `codex`) chooses which agent CLI runs the
  curator; `NOESIS_CURATOR_CODEX_BIN` names the Codex executable. The spend cap applies to Claude
  only.
- `install.sh --with-neo4j` generates a password, starts Neo4j with Docker on `127.0.0.1` and
  initialises the store.
- `noesis --help` shows a banner and groups the commands into Capture, Memory, Recall and Setup;
  `-h` is a shortcut for `--help`.
- `noesis capture runs` with no `--session` and no ambient session id lists the most recent
  journal entries of every session, newest first, instead of failing with
  `CAPTURE_202_SESSION_ID_MISSING`; it works from any folder. Each row shows time, repository,
  short session label, outcome and detail; `--json` returns `scope: "all"` and each run carries
  `session_id`, `repo_id` and `session_label`. `--limit` applies; `--children` needs a session.
- `skills install [--dir PATH]` writes the agent skill stub (default `$CLAUDE_CONFIG_DIR/skills`
  or `~/.claude/skills`) and `skills uninstall` removes it, so the skill installs without a
  checkout or Node.js. The stub now ships in the wheel. `skills status [--dir PATH]` compares the
  installed stub with this version's (`current`, `outdated` or `missing`, following a link made by
  `npx skills add`) and names the command that refreshes it.

- Optional semantic search (C5b, English only): `noesis[semantic]` extra (CPU ONNX, no torch),
  pinned `BAAI/bge-small-en-v1.5` in Neo4j's native 384-dim cosine vector index over
  Retrieval-owned `:Embedding` chunk nodes (448-token windows, 64 overlap; nothing truncated).
  New `noesis index model prepare`, `noesis index embedder serve` and `search --semantic`;
  `NOESIS_RETRIEVAL_SEMANTIC_MODE=resident|per-call|off`. Identifier-like queries keep the
  lexical+graph order. Index sync/rebuild hold a renewed, fenced lease and persist the built
  profile; a space being rebuilt is unavailable to semantic search.

- Rebuild `noesis recall` over Knowledge and Retrieval with revision citations, authority
  labels, redacted model-free digests, isolated synthesis and observed catalog availability.
- Discover live imported links and accepted supersession paths without transferring
  endorsement; tolerate unknown change-feed kinds while preserving contiguous cursors.

- Import vault wiki links, embeds and relative Markdown note links as versioned graph edge
  sets, with preview counts, ambiguous-target diagnostics and unchanged-record backfill.
  Run `noesis store init` to install the additive `links` schema step.

- `noesis vault doctor` and `noesis vault migrate --plan <file> [--apply]`: restructure a vault
  to the manifest layout from a plan, crash-safe and idempotent, with wikilinks kept pointing at
  moved files.
- Manifest `groups`: repositories matched by remote glob or name keep their notes under a group
  root (e.g. a gitignored `company/<org>/repos/`); `vault doctor` reports misplaced notes.
- Default kinds `drift` (folder `drift`) and `dependency` (folder `dependencies`).

## [0.1.1] - 2026-11-09

### Fixed

- Make `notes recall` search task sentences keyword by keyword when using the
  Obsidian MCP backend, so repository-scoped notes are discoverable.

### Tests

- Add an integration regression test covering recall through Obsidian MCP
  within an explicit repository area.
