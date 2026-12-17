"""agent-autoloop: init | run | status | adapters"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

from . import __version__, config, gates, progress, state
from .adapters import builtin, resolve
from .config import ConfigError
from .guards import Guards
from .runner import run_agent

EXIT_DONE, EXIT_STOPPED, EXIT_USAGE, EXIT_MISSING, EXIT_DIRTY, EXIT_INTERRUPTED = 0, 1, 2, 3, 4, 130
COUNTDOWN_STEP = 30.0


def say(msg: str) -> None:
    print(f"[autoloop] {msg}", flush=True)


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    for name in ("autoloop.toml", "PROMPT.md", "TASKS.md"):
        dest = root / name
        if dest.exists() and not args.force:
            say(f"{name} exists, left alone (use --force to overwrite)")
            continue
        dest.write_text(
            (resources.files("agent_autoloop") / "templates" / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
        say(f"wrote {name}")
    (root / ".autoloop").mkdir(exist_ok=True)
    return 0


def cmd_adapters(args: argparse.Namespace) -> int:
    for name, a in builtin().items():
        found = "installed" if a.installed() else "not on PATH"
        print(f"{name:<8} {found:<12} {' '.join(a.argv)}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    root = Path(args.dir).resolve()
    s = state.load(root)
    if s is None:
        print("no run yet in this folder")
        return 0
    for k in ("status", "reason", "iterations", "started_at", "updated_at", "open_tasks", "verify_ok"):
        if k in s:
            print(f"{k}: {s[k]}")
    logs = sorted((state.dir_of(root) / "logs").glob("*.log")) if (state.dir_of(root) / "logs").exists() else []
    if logs:
        print(f"last log: {logs[-1]}")
    return 0


def countdown(seconds: float, why: str, sleep: Any = time.sleep) -> None:
    left = seconds
    while left > 0:
        step = min(COUNTDOWN_STEP, left)
        say(f"{why}: waiting {int(left)}s")
        sleep(step)
        left -= step


def limited(output: str, patterns: list[str]) -> bool:
    low = output.lower()
    return any(p.lower() in low for p in patterns)


def cmd_run(args: argparse.Namespace) -> int:
    root = Path(args.dir).resolve()
    try:
        cfg = config.load(root / "autoloop.toml")
        if args.max_iter:
            cfg.max_iterations = args.max_iter
        if args.max_minutes:
            cfg.max_minutes = args.max_minutes
        if not cfg.verify:
            raise ConfigError('autoloop.toml needs a \'verify\' argv list, for example verify = ["pytest", "-q"]')
        adapter = resolve(cfg)
        prompt_path = root / cfg.prompt_file
        if not prompt_path.exists():
            raise ConfigError(f"{prompt_path} not found. Run: agent-autoloop init")
    except ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_USAGE
    base_prompt = prompt_path.read_text(encoding="utf-8")
    prompt = f"{base_prompt}\n\nWhen all tasks are done and the tests pass, print {cfg.done_marker} on its own line."
    if args.dry_run:
        argv = adapter.build(prompt, str(prompt_path), args.resume)
        say("dry run: nothing is spawned. Iteration 1 would run:")
        print(" ".join(a if len(a) < 80 else a[:77] + "..." for a in argv))
        print(f"verify: {' '.join(cfg.verify)}")
        return 0
    if not adapter.installed():
        print(f"error: '{adapter.argv[0]}' is not on PATH. See: agent-autoloop adapters", file=sys.stderr)
        return EXIT_MISSING
    if progress.is_repo(root) and not args.allow_dirty:
        dirty = progress.dirty_entries(root, {"autoloop.toml", cfg.prompt_file, cfg.tasks_file})
        if dirty:
            print(
                "error: the git tree has uncommitted changes (the loop could not tell its own edits from yours):",
                file=sys.stderr,
            )
            for line in dirty[:8]:
                print(f"  {line}", file=sys.stderr)
            print("Commit or stash them, or pass --allow-dirty.", file=sys.stderr)
            return EXIT_DIRTY
    guards = Guards(cfg)
    st: dict[str, Any] = {
        "status": "running",
        "iterations": 0,
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "agent": cfg.agent,
    }
    try:
        return loop(root, cfg, adapter, prompt, prompt_path, guards, st, args)
    except KeyboardInterrupt:
        st.update(status="interrupted", reason="Ctrl+C", updated_at=datetime.now(UTC).isoformat(timespec="seconds"))
        state.save(root, st)
        say("interrupted; state saved")
        return EXIT_INTERRUPTED


def finish(root: Path, st: dict[str, Any], status: str, reason: str) -> None:
    st.update(status=status, reason=reason, updated_at=datetime.now(UTC).isoformat(timespec="seconds"))
    state.save(root, st)
    say(f"{status}: {reason}")


def loop(
    root: Path,
    cfg: config.Config,
    adapter: Any,
    prompt: str,
    prompt_path: Path,
    guards: Guards,
    st: dict[str, Any],
    args: argparse.Namespace,
) -> int:
    tasks_path = root / cfg.tasks_file
    while True:
        reason = guards.stop_reason()
        if reason:
            finish(root, st, "stopped", reason)
            return EXIT_STOPPED
        slept = guards.wait_for_call_slot()
        if slept:
            say(f"calls/hour budget used; slept {int(slept)}s")
        n = guards.iterations + 1
        attempts = 0
        while True:
            say(f"iteration {n}: running {cfg.agent}")
            guards.record_call() if attempts == 0 else None
            result = run_agent(
                adapter.build(prompt, str(prompt_path), args.resume and n > 1),
                root,
                state.log_path(root, n),
                cfg.agent_timeout_minutes * 60,
            )
            if result.timed_out:
                say(f"agent timed out after {cfg.agent_timeout_minutes} minutes and was killed")
            if not result.timed_out and limited(result.output, adapter.rate_limit) and (result.exit_code or 0) != 0:
                attempts += 1
                if attempts > 3:
                    finish(root, st, "stopped", "rate limit still hit after 3 waits")
                    return EXIT_STOPPED
                countdown(cfg.rate_limit_wait_seconds, "rate limit")
                continue
            break
        tasks_text = tasks_path.read_text(encoding="utf-8") if tasks_path.exists() else ""
        gate = gates.evaluate(
            cfg.verify, root, tasks_text, result.output, cfg.done_marker, cfg.verify_timeout_minutes * 60
        )
        st.update(
            iterations=n,
            open_tasks=gate.open_tasks,
            verify_ok=gate.verify_ok,
            updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        state.save(root, st)
        say(
            f"iteration {n}: verify {'passed' if gate.verify_ok else 'FAILED'}, {gate.open_tasks} open task(s), done marker {'seen' if gate.marker_seen else 'not seen'}"
        )
        if gate.done:
            finish(root, st, "done", "verify passed, no open tasks, done marker printed")
            return EXIT_DONE
        reason = guards.observe(progress.fingerprint(root), gate.verify_ok, gate.tail_hash)
        if reason:
            finish(root, st, "stopped", reason)
            return EXIT_STOPPED


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agent-autoloop", description="Re-run a headless coding agent until your tests pass."
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", help="write autoloop.toml, PROMPT.md and TASKS.md")
    i.add_argument("dir", nargs="?", default=".")
    i.add_argument("--force", action="store_true")
    i.set_defaults(fn=cmd_init)
    r = sub.add_parser("run", help="run the loop")
    r.add_argument("dir", nargs="?", default=".")
    r.add_argument("--max-iter", type=int)
    r.add_argument("--max-minutes", type=int)
    r.add_argument("--dry-run", action="store_true", help="print the argv, spawn nothing")
    r.add_argument(
        "--resume", action="store_true", help="continue the agent's session between iterations (default: fresh context)"
    )
    r.add_argument("--allow-dirty", action="store_true")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("status", help="show the last run")
    s.add_argument("dir", nargs="?", default=".")
    s.set_defaults(fn=cmd_status)
    sub.add_parser("adapters", help="list built-in agent templates").set_defaults(fn=cmd_adapters)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
