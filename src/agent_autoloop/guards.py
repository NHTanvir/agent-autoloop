"""Budgets and breakers. Time comes from an injectable clock so tests never sleep."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from .config import Config


@dataclass
class Guards:
    cfg: Config
    now: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    started: float = 0.0
    iterations: int = 0
    calls: deque[float] = field(default_factory=deque)
    last_fp: str | None = None
    stalled: int = 0
    last_fail: str | None = None
    same_fail: int = 0

    def __post_init__(self) -> None:
        self.started = self.now()

    def stop_reason(self) -> str | None:
        """A budget that is used up (checked before each call)."""
        if self.iterations >= self.cfg.max_iterations:
            return f"max iterations reached ({self.cfg.max_iterations})"
        if (self.now() - self.started) / 60 >= self.cfg.max_minutes:
            return f"max minutes reached ({self.cfg.max_minutes})"
        return None

    def wait_for_call_slot(self) -> float:
        """Sleep, not exit, until another call fits the hourly budget. Returns the seconds slept."""
        cutoff = self.now() - 3600
        while self.calls and self.calls[0] < cutoff:
            self.calls.popleft()
        wait = 0.0
        if len(self.calls) >= self.cfg.calls_per_hour:
            wait = self.calls[0] + 3600 - self.now()
            if wait > 0:
                self.sleep(wait)
        return max(0.0, wait)

    def record_call(self) -> None:
        self.calls.append(self.now())
        self.iterations += 1

    def observe(self, fingerprint: str, verify_ok: bool, tail_hash: str) -> str | None:
        """Update the stall and same-failure breakers after an iteration; a reason when one trips."""
        self.stalled = self.stalled + 1 if fingerprint == self.last_fp else 0
        self.last_fp = fingerprint
        if verify_ok:
            self.same_fail, self.last_fail = 0, None
        else:
            self.same_fail = self.same_fail + 1 if tail_hash == self.last_fail else 1
            self.last_fail = tail_hash
        if self.stalled >= self.cfg.stall_after:
            return f"stalled: {self.cfg.stall_after} iterations with no change to the repository"
        if self.same_fail >= self.cfg.same_failure_after:
            return f"same failure {self.cfg.same_failure_after} times in a row (identical verify output)"
        return None
