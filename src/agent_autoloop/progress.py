"""Progress fingerprint: git HEAD plus a hash of `git status --porcelain`; a file listing hash outside git."""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

SKIP = {".git", ".autoloop", "node_modules", ".venv", "__pycache__"}


def _git(cwd: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=False)
    except FileNotFoundError:
        return None
    return r.stdout if r.returncode == 0 else None


def is_repo(cwd: Path) -> bool:
    return _git(cwd, "rev-parse", "--is-inside-work-tree") is not None


def fingerprint(cwd: Path) -> str:
    head = _git(cwd, "rev-parse", "HEAD")
    status = _git(cwd, "status", "--porcelain")
    if head is not None or status is not None:
        lines = [ln for ln in (status or "").splitlines() if ".autoloop/" not in ln]
        return hashlib.sha256(((head or "") + "\n" + "\n".join(lines)).encode()).hexdigest()
    h = hashlib.sha256()
    count = 0
    for root, dirs, files in os.walk(cwd):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for f in sorted(files):
            p = Path(root, f)
            try:
                st = p.stat()
            except OSError:
                continue
            h.update(f"{p.relative_to(cwd)}:{st.st_size}:{int(st.st_mtime)}".encode())
            count += 1
            if count > 20000:
                return h.hexdigest()
    return h.hexdigest()


def dirty_entries(cwd: Path, ignore: set[str]) -> list[str]:
    """Tracked changes and untracked files other than autoloop's own."""
    out = _git(cwd, "status", "--porcelain") or ""
    result = []
    for line in out.splitlines():
        name = line[3:].strip().strip('"')
        if line.startswith("??") and (name in ignore or name.startswith(".autoloop")):
            continue
        result.append(line)
    return result
