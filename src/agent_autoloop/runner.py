"""One agent run: spawn without a shell, tee output to a log, kill the whole process tree on timeout."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class RunResult:
    exit_code: int | None
    timed_out: bool
    output: str
    seconds: float


def kill_tree(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def run_agent(argv: list[str], cwd: Path, log: Path, timeout_s: float, echo: bool = True) -> RunResult:
    log.parent.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, object] = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    start = time.monotonic()
    chunks: list[bytes] = []
    with log.open("wb") as fh:
        try:
            proc = subprocess.Popen(
                argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kwargs
            )  # type: ignore[call-overload]
        except FileNotFoundError:
            msg = f"command not found: {argv[0]}\n".encode()
            fh.write(msg)
            return RunResult(127, False, msg.decode(), 0.0)

        def pump() -> None:
            assert proc.stdout is not None
            for line in iter(proc.stdout.readline, b""):
                chunks.append(line)
                fh.write(line)
                fh.flush()
                if echo:
                    sys.stdout.write(line.decode("utf-8", "replace"))
                    sys.stdout.flush()

        t = threading.Thread(target=pump, daemon=True)
        t.start()
        timed_out = False
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tree(proc)
        except KeyboardInterrupt:
            kill_tree(proc)
            raise
        t.join(timeout=5)
    return RunResult(
        None if timed_out else proc.returncode,
        timed_out,
        b"".join(chunks).decode("utf-8", "replace"),
        time.monotonic() - start,
    )
