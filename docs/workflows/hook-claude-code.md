# `hook claude-code` (run by Claude Code, never by hand)

```mermaid
flowchart TD
    start(["stdin: hook JSON"]) --> guard{"NOESIS_HOOK=1?<br/>(curator's own run)"}
    guard -->|yes| quiet(["return: print nothing, exit 0"])
    guard -->|no| parse{"ClaudeCodeHookPayload<br/>valid JSON?"}
    parse -->|no| quiet
    parse -->|yes| route{"route(payload)<br/>Capture inbound ACL"}
    route -->|"PostToolUse, Bash, git commit (optional fast path)"| rc[RecordCommitCommand]
    route -->|Stop| fl["FlushCaptureCommand final=false"]
    route -->|SessionEnd| ff["FlushCaptureCommand final=true"]
    route -->|anything else| quiet
    rc --> res["ResolveSessionIdentityHandler<br/>payload id -> stored id in this repo"]
    fl --> res
    ff --> res
    res --> auto{"session exists?"}
    auto -->|"no: in a git repo, capture.auto_enable, not turned off"| en["auto-enable: live session, baseline = every worktree HEAD"]
    auto -->|"no: outside a repo, or auto_enable false"| quiet
    auto -->|yes| g0{session enabled?}
    en --> g0
    g0 -->|"no (capture off)"| j1["journal: not_opted_in"]
    g0 -->|yes| git["GitCliVcsReader: common dir, every worktree's HEAD<br/>(git rev-parse, worktree list, git log)"]
    git --> rec["reconcile rewrites first (amend, rebase, reset --hard, force-push):<br/>drop unreachable pending, map rewritten by patch-id,<br/>HEAD behind baseline resets it and records nothing"]
    rec --> cand{"commits in baseline..HEAD<br/>of each worktree, any tool"}
    cand -->|none| j3["journal: no_new_commit"]
    cand -->|some| pend["session.pending += commits<br/>(subject, stat, patch-id, branch, repo)"] --> j2["journal: marked"]

    j2 --> fh[FlushCaptureHandler, on Stop / SessionEnd]
    fh --> s1{enabled?} -->|no| k1[not_opted_in]
    s1 -->|yes| s2{pending commits?} -->|no| k2[no_pending]
    s2 -->|yes| s3{"outside debounce?<br/>(final skips it)"} -->|no| k3[debounced]
    s3 -->|yes| s4{"significant size?<br/>files >= MIN_FILES or lines >= MIN_LINES"}
    s4 -->|"no, not final"| k4["trivial: keep waiting"]
    s4 -->|"no, final"| k5["trivial_dropped: pending cleared"]
    s4 -->|yes| s5{transcript readable?} -->|no| k6[transcript_unreadable]
    s5 -->|yes| s6{real work in this turn?} -->|no| k7[no_real_work]
    s6 -->|yes| mkbrief["build WorkBriefContract<br/>commits, branch, diff stat, goal, excerpt"]
    mkbrief --> mode{session mode}
    mode -->|dry-run| dry["DryRunPublisher: write brief file only"]
    mode -->|live| live["DetachedProcessPublisher: write brief file + spawn curate"]
    dry --> ok["handed_over: cursor moves, pending cleared"]
    live --> ok
    live -.->|spawn failed| fail["handover_failed / abandoned"]

    errors(["any unexpected error at any step:<br/>append to state/capture/hook-errors.log, still exit 0"])
```

Every outcome (`k1`..`k7`, `ok`, `fail`) is a journal line, which is what `capture runs` shows.

Triggers come from repository state, never from tool names: Stop and SessionEnd compare worktree
HEADs with the baseline stored in the session (`observed_heads`), so every commit is found
wherever and however it was made. The PostToolUse `git commit*` hook is only an optional fast
path. A sha is provenance, not a key; a journal outcome in `capture runs` shows a reconciled
rewrite ([ADR-0009](../adr/0009-state-based-capture.md)).

Cost: a hook runs a few git calls (`rev-parse --git-common-dir`, `worktree list --porcelain`,
one `git log` over the HEADs, `git patch-id --stable` per new commit), about ten milliseconds in
total. Each hand-over runs one `claude -p` curator call. A flush takes the repository name, path and branch from the recorded commits.

Back to [workflows](README.md).
