"""Filesystem locations. Everything under the data directory is local-only and git-ignored."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _repo_root() -> Path:
    # src/fh6/config.py -> repo root is three levels up
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Paths:
    data: Path

    @property
    def raw(self) -> Path:
        return self.data / "raw"

    @property
    def reports(self) -> Path:
        return self.data / "reports"

    @property
    def telemetry(self) -> Path:
        return self.data / "telemetry"

    @property
    def database(self) -> Path:
        return self.data / "fh6.sqlite"

    def ensure(self) -> Paths:
        for p in (self.data, self.raw, self.reports):
            p.mkdir(parents=True, exist_ok=True)
        return self


def get_paths() -> Paths:
    """Data directory: $FH6_DATA_DIR if set, else <repo>/data."""
    env = os.environ.get("FH6_DATA_DIR")
    return Paths(data=Path(env).expanduser().resolve() if env else _repo_root() / "data")
