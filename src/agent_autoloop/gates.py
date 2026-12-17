"""The exit gate: verify exits 0, no open checkbox, and the agent printed the done marker."""

from __future__ import annotations

import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import checklist


@dataclass
class Gate:
    verify_ok: bool
    verify_tail: str
    tail_hash: str
    open_tasks: int
    marker_seen: bool

    @property
    def done(self) -> bool:
        return self.verify_ok and self.open_tasks == 0 and self.marker_seen


def run_verify(argv: list[str], cwd: Path, timeout_s: float) -> tuple[bool, str]:
    try:
        r = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
    except FileNotFoundError:
        return False, f"verify command not found: {argv[0]}"
    except subprocess.TimeoutExpired:
        return False, f"verify timed out after {timeout_s:.0f}s"
    return r.returncode == 0, (r.stdout + r.stderr)


def evaluate(
    verify: list[str], cwd: Path, tasks_text: str, agent_output: str, marker: str, timeout_s: float = 1200
) -> Gate:
    ok, out = run_verify(verify, cwd, timeout_s)
    tail = "\n".join(out.strip().splitlines()[-30:])
    open_, _ = checklist.count(tasks_text)
    return Gate(ok, tail, hashlib.sha256(tail.encode()).hexdigest()[:16], open_, marker in agent_output)
