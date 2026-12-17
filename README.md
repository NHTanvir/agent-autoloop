# agent-autoloop: the Ralph loop for any coding agent, done when your tests pass

```
uvx agent-autoloop init            # autoloop.toml, PROMPT.md, TASKS.md
uvx agent-autoloop run             # claude -p / codex exec / gemini -p, again and again
uvx agent-autoloop run --dry-run   # print the argv, spawn nothing
uvx agent-autoloop status
```

- **Any headless agent.** Adapters are argv templates (`claude -p`, `codex exec`, `gemini -p`) plus `[agents.<name>]` in `autoloop.toml` for any other CLI (`{prompt}` is the prompt text, `{prompt_file}` its path). Never a shell string.
- **Exit on evidence.** Done = your `verify` command exits 0 **and** `TASKS.md` has no open `- [ ]` **and** the agent printed `AUTOLOOP_DONE`. No natural-language scoring.
- **Fresh context each iteration.** State lives on disk (`TASKS.md`, `.autoloop/notes.md`); `--resume` continues the agent's session instead (Claude only).
- **Guards:** max iterations, max minutes, calls/hour (sleeps, never exits), a stall breaker (N iterations with no git change), a same-failure breaker (identical verify output). A rate-limit message makes it wait, retry up to 3 times, then stop with the reason.
- **Stdlib only**, Windows included: `subprocess` timeouts kill the whole process tree (`taskkill /T` on Windows). `autoloop.toml` is read as data with `tomllib`, never executed, unknown keys are errors.
- Refuses a dirty git tree unless `--allow-dirty`. Never pushes, opens PRs or merges.

Exit codes: 0 done, 1 stopped by a guard, 2 config/usage, 3 agent not on PATH, 4 dirty tree, 130 Ctrl+C.

## Limits

- Built-in templates give the agent file-edit rights only for Claude (`--permission-mode acceptEdits`) and Codex (`--full-auto`); Gemini runs with its defaults. Review them with `agent-autoloop adapters` and override in `[agents.*]`.
- Agent versions the templates were written against: Claude Code 2.1, codex-cli 0.45, gemini 0.1.18; the loop itself has only been exercised with fakes.
- No dashboard, no queue, no sandbox: run the loop inside your own container if you need one.

MIT licensed.
