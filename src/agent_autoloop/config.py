"""autoloop.toml, read with tomllib as data. Unknown keys and wrong types are errors."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(Exception):
    pass


@dataclass
class Config:
    agent: str = "claude"
    verify: list[str] = field(default_factory=list)
    max_iterations: int = 30
    max_minutes: int = 240
    calls_per_hour: int = 40
    stall_after: int = 3
    same_failure_after: int = 4
    agent_timeout_minutes: int = 60
    verify_timeout_minutes: int = 20
    rate_limit_wait_seconds: int = 300
    prompt_file: str = "PROMPT.md"
    tasks_file: str = "TASKS.md"
    done_marker: str = "AUTOLOOP_DONE"
    agents: dict[str, dict[str, Any]] = field(default_factory=dict)


INT_KEYS = (
    "max_iterations",
    "max_minutes",
    "calls_per_hour",
    "stall_after",
    "same_failure_after",
    "agent_timeout_minutes",
    "verify_timeout_minutes",
    "rate_limit_wait_seconds",
)
STR_KEYS = ("agent", "prompt_file", "tasks_file", "done_marker")
AGENT_KEYS = {"argv", "resume_args", "rate_limit"}


def parse(data: dict[str, Any], where: str = "autoloop.toml") -> Config:
    cfg = Config()
    known = {"verify", "agents", *INT_KEYS, *STR_KEYS}
    for key in data:
        if key not in known:
            raise ConfigError(f"{where}: unknown key '{key}' (known: {', '.join(sorted(known))})")
    for key in INT_KEYS:
        if key in data:
            v = data[key]
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise ConfigError(f"{where}: '{key}' must be a positive integer")
            setattr(cfg, key, v)
    for key in STR_KEYS:
        if key in data:
            if not isinstance(data[key], str) or not data[key]:
                raise ConfigError(f"{where}: '{key}' must be a non-empty string")
            setattr(cfg, key, data[key])
    if "verify" in data:
        v = data["verify"]
        if not isinstance(v, list) or not v or not all(isinstance(x, str) for x in v):
            raise ConfigError(
                f'{where}: \'verify\' must be an argv list of strings, for example ["pytest", "-q"] (never a shell string)'
            )
        cfg.verify = list(v)
    for name, spec in (data.get("agents") or {}).items():
        if not isinstance(spec, dict):
            raise ConfigError(f"{where}: [agents.{name}] must be a table")
        for k in spec:
            if k not in AGENT_KEYS:
                raise ConfigError(
                    f"{where}: [agents.{name}] unknown key '{k}' (known: {', '.join(sorted(AGENT_KEYS))})"
                )
        for k, v in spec.items():
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                raise ConfigError(f"{where}: [agents.{name}].{k} must be a list of strings")
        cfg.agents[name] = dict(spec)
    return cfg


def load(path: Path) -> Config:
    if not path.exists():
        raise ConfigError(f"{path} not found. Run: agent-autoloop init")
    try:
        return parse(tomllib.loads(path.read_text(encoding="utf-8")), str(path))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path} is not valid TOML: {error}") from error
