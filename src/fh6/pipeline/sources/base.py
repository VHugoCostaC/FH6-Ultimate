"""Source descriptors and the provenance manifest written next to every raw file."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class SourceInfo:
    key: str
    name: str
    url: str
    terms_note: str


@dataclass(frozen=True)
class Manifest:
    """Provenance of one fetched raw file. Stored as <raw file>.manifest.json."""

    source_key: str
    url: str
    fetched_at: str  # ISO 8601 UTC
    file_name: str
    file_bytes: int
    sha256: str
    http_last_modified: str | None
    http_etag: str | None

    def write(self, raw_file: Path) -> Path:
        path = manifest_path(raw_file)
        path.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def read(cls, raw_file: Path) -> Manifest:
        return cls(**json.loads(manifest_path(raw_file).read_text(encoding="utf-8")))


def manifest_path(raw_file: Path) -> Path:
    return raw_file.with_name(raw_file.name + ".manifest.json")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
