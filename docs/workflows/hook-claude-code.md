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
    res --> disp{"hook_commands._dispatch"}
    disp -->|PostToolUse| rch[RecordCommitHandler]
    disp -->|"Stop / SessionEnd: record first"| rnc["RecordNewCommitsHandler<br/>(a failure is logged, the flush still runs)"]
    rch --> prov["SessionProvisioner"]
    rnc --> prov
    prov --> g0{"session exists?"}
    g0 -->|"never created: in a git repo and capture.auto_enable"| en["create enabled live session<br/>journal: enabled (auto, live)"]
    g0 -->|"never created: outside a repo or auto_enable false"| j1["journal: not_in_repo / not_opted_in"]
    g0 -->|"exists, switched off (capture off)"| j1b["journal: not_opted_in"]
    g0 -->|"exists, on"| git["GitCliVcsReader: common dir, every worktree's HEAD"]
    en --> git
    git --> mv{"CommitRangeRecorder: how did each HEAD move<br/>since the baseline? (git ancestry)"}
    mv -->|"git cannot tell"| hold["baseline held, not advanced"]
    mv -->|"behind or diverged (reset, rebase, amend, force-push)"| rec["reconcile: drop unreachable pending, map rewritten by patch-id,<br/>baseline moves to HEAD, records nothing for that move<br/>journal: history_rewritten"]
    mv -->|advanced| rng["commits_since: baseline..HEAD, first parent, no merges,<br/>newest 50 (truncation noted in the detail)"]
    mv -->|"no baseline yet"| first{"HEAD committed within 120 s?"}
    first -->|"one worktree"| pend
    first -->|"several"| j4["journal: ambiguous_worktree<br/>nothing recorded, stays a candidate"]
    first -->|none| j3
    rng -->|none| j3["journal: no_new_commit (quiet on Stop)"]
    rng -->|some| pend["session.pending += commits<br/>(subject, stat, patch-id, branch, repo)"] --> j2["journal: marked"]

    j2 --> fh["FlushCaptureHandler (Stop / SessionEnd, after the record step; never auto-enables)"]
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

Every outcome (`j1`..`j4`, `k1`..`k7`, `ok`, `fail`) is a journal line, which is what `capture runs` shows.

Triggers come from repository state, never from tool names: Stop and SessionEnd compare worktree
HEADs with the baseline stored in the session (`observed_heads`), so every commit is found
wherever and however it was made. The PostToolUse `git commit*` hook is only an optional fast
path. A sha is provenance, not a key; the `history_rewritten` outcome in `capture runs` shows a
reconciled rewrite ([ADR-0009](../adr/0009-state-based-capture.md)).

Cost: a hook runs a few git calls (`rev-parse --git-common-dir`, `worktree list --porcelain`,
one `git log` over the HEADs, `git patch-id --stable` per new commit), about ten milliseconds in
total. Each hand-over runs one `claude -p` curator call. A flush takes the repository name, path and branch from the recorded commits.

Back to [workflows](README.md).
