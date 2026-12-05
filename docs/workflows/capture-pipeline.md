# The whole pipeline: from a commit to a record

The other pages are pieces of this single flow. Claude Code runs the hooks; nobody types
them. Installing the hooks is the opt-in: the first hook of a session inside a git repository
auto-enables a live session (when it records its first commits), and commits are found by comparing repository state, not by
matching a command ([ADR-0009](../adr/0009-state-based-capture.md)).

```mermaid
sequenceDiagram
    autonumber
    actor Dev as You (in Claude Code)
    participant CC as Claude Code
    participant Hook as noesis hook claude-code
    participant Cap as Capture handlers
    participant State as state dir<br/>capture/sessions, journal, briefs
    participant Cur as noesis curate brief<br/>(detached process)
    participant LLM as claude -p (curator)
    participant Store as knowledge store (Neo4j)

    Dev->>CC: work, commit with any tool (git, a commit helper, an IDE)
    CC->>Hook: first hook of the session (any event) JSON on stdin
    Note over Hook,Cap: on Stop / SessionEnd, hook_commands._dispatch first runs RecordNewCommits(S, cwd)
    Hook->>Cap: RecordNewCommits(S, cwd): auto-enable S (live) if never created, in a git repo and capture.auto_enable (not after `capture off`)
    Cap->>Cap: reconcile rewrites: drop unreachable pending, map rewritten by patch-id, HEAD behind baseline resets it (journal: history_rewritten); git cannot answer: baseline held
    Cap->>State: every commit in baseline..HEAD (first parent, no merges, newest 50): subject, stat, patch-id, branch, repo, added to pending
    Hook->>Cap: FlushCapture(S, transcript, final) (never auto-enables)
    Note over CC,Hook: optional fast path: PostToolUse (git commit*) marks the commit sooner
    Cap->>Cap: gates: enabled, pending, debounce, size, transcript, real work
    Cap->>State: write briefs/S/TIME-HEAD.json (WorkBriefContract)
    Cap->>Cur: spawn detached, NOESIS_HOOK=1, stdout -> .result.json
    Hook-->>CC: prints nothing, exit 0
    Cur->>Store: look up related records
    Cur->>LLM: system prompt + brief + related records
    LLM-->>Cur: candidates (knowledge / experience / skip)
    Cur->>Store: write proposed records (capture never accepts)
    Cur->>State: .result.json (read by `noesis capture runs`)
```

`noesis capture on --session S` stays optional: `--mode dry-run`, `--parent`, forcing a session on.

Back to [workflows](README.md).
