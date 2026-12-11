# `noesis hook` and `noesis integrate`

Connect noesis to an agent. Flows: [hook](../workflows/hook-claude-code.md),
[integrate](../workflows/integrate-claude-code.md).

| Command | Does |
|---|---|
| `hook claude-code` | Handle one Claude Code hook event (Stop, SessionEnd, and the optional PostToolUse `git commit` fast path). The first hook of a session inside a git repository auto-enables capture; Stop and SessionEnd record every commit in baseline..HEAD, whatever tool made it. Reads the hook JSON on stdin, prints nothing, always exits 0. Run by Claude Code, never by hand. |
| `integrate claude-code install` | Add the noesis hooks (Stop, SessionEnd, and the optional PostToolUse `git commit` fast path) to Claude Code's settings; other hooks are kept. Previews first, writes with `--yes`. Installing the hooks is the opt-in for capture ([ADR-0009](../adr/0009-state-based-capture.md)). |
| `integrate claude-code uninstall` | Remove every noesis hook; other hooks are kept. Previews first, writes with `--yes`. |
| `integrate claude-code status` | Show which noesis hooks are registered. |
| `hook codex` | The same for one Codex hook event (Stop, SessionEnd). Prints `{}`, always exits 0. |
| `integrate codex install` | Add the noesis hooks (Stop, SessionEnd) to Codex's `hooks.json`; other hooks are kept. Previews first, writes with `--yes`. Codex runs them only after you trust them with `/hooks` ([ADR-0010](../adr/0010-agent-neutral-capture-and-curation.md)). |
| `integrate codex uninstall` | Remove every noesis hook from `hooks.json`; other hooks are kept. |
| `integrate codex status` | Show which noesis hooks are registered. |
