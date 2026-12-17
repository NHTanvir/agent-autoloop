"""Built-in adapters merged with the user's [agents.*] tables."""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass, field
from importlib import resources

from .config import Config, ConfigError


@dataclass
class Adapter:
    name: str
    argv: list[str]
    resume_args: list[str] = field(default_factory=list)
    rate_limit: list[str] = field(default_factory=list)

    def build(self, prompt: str, prompt_file: str, resume: bool = False) -> list[str]:
        argv = [a.replace("{prompt}", prompt).replace("{prompt_file}", prompt_file) for a in self.argv]
        return argv + (self.resume_args if resume else [])

    def installed(self) -> bool:
        return shutil.which(self.argv[0]) is not None


def builtin() -> dict[str, Adapter]:
    data = tomllib.loads((resources.files("agent_autoloop") / "adapters.toml").read_text(encoding="utf-8"))
    return {n: Adapter(n, **spec) for n, spec in data.items()}


def resolve(cfg: Config) -> Adapter:
    table = builtin()
    for name, spec in cfg.agents.items():
        base = table.get(name)
        table[name] = Adapter(
            name,
            list(spec.get("argv", base.argv if base else [])),
            list(spec.get("resume_args", base.resume_args if base else [])),
            list(spec.get("rate_limit", base.rate_limit if base else [])),
        )
    if cfg.agent not in table:
        raise ConfigError(
            f"agent '{cfg.agent}' is not known. Built in: claude, codex, gemini; or define [agents.{cfg.agent}] with argv"
        )
    adapter = table[cfg.agent]
    if not adapter.argv:
        raise ConfigError(f"[agents.{cfg.agent}] needs an argv list")
    return adapter
