"""Count `- [ ]` and `- [x]` items in a task list, skipping code fences."""

from __future__ import annotations

import re

ITEM = re.compile(r"^\s*[-*+]\s+\[( |x|X)\]\s")


def count(text: str) -> tuple[int, int]:
    """(open, done). Bracketed dates and links never match: the box must be exactly `[ ]` or `[x]`."""
    open_, done = 0, 0
    fence = ""
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            fence = "" if fence == marker else (fence or marker)
            continue
        if fence:
            continue
        m = ITEM.match(line)
        if m:
            if m.group(1) == " ":
                open_ += 1
            else:
                done += 1
    return open_, done
