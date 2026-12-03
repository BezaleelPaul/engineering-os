"""Paths and defaults, overridable by environment for tests and deployments."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _expand(path: str) -> Path:
    return Path(os.path.expandvars(path)).expanduser()


@dataclass
class Config:
    db: Path = field(default_factory=lambda: _expand(
        os.environ.get("ENGOS_DB", "~/.engos/engos.db")))
    catalogs: list[Path] = field(default_factory=lambda: [
        _expand(p) for p in os.environ.get(
            "ENGOS_CATALOGS", "~/.gemini/config/skills").split(":")
        if p
    ])
    taxonomy: Path = field(default_factory=lambda: _expand(os.environ.get(
        "ENGOS_TAXONOMY",
        "~/.gemini/repos/engineering-skills/taxonomy/engineering-taxonomy.json")))
    scaffolds: Path = field(default_factory=lambda: _expand(os.environ.get(
        "ENGOS_SCAFFOLDS",
        "~/.gemini/repos/engineering-skills/scaffolds")))

    def ensure(self) -> "Config":
        self.db.parent.mkdir(parents=True, exist_ok=True)
        return self
