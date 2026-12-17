""".autoloop/state.json (atomic write) and logs/NNN.log."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def dir_of(root: Path) -> Path:
    return root / ".autoloop"


def log_path(root: Path, n: int) -> Path:
    return dir_of(root) / "logs" / f"{n:03d}.log"


def save(root: Path, state: dict[str, Any]) -> None:
    d = dir_of(root)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "state.json.tmp"
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, d / "state.json")


def load(root: Path) -> dict[str, Any] | None:
    f = dir_of(root) / "state.json"
    if not f.exists():
        return None
    data: dict[str, Any] = json.loads(f.read_text(encoding="utf-8"))
    return data
