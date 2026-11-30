"""Recorded packets: each packet as a 2-byte little-endian length followed by its bytes."""

from __future__ import annotations

import struct
from collections.abc import Iterable, Iterator
from pathlib import Path


def write(path: Path, packets: Iterable[bytes]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("wb") as f:
        for p in packets:
            f.write(struct.pack("<H", len(p)))
            f.write(p)
            n += 1
    return n


def read(path: Path) -> Iterator[bytes]:
    data = path.read_bytes()
    i = 0
    while i + 2 <= len(data):
        (n,) = struct.unpack_from("<H", data, i)
        i += 2
        if i + n > len(data):
            raise ValueError(f"{path.name}: truncated packet at byte {i}")
        yield data[i : i + n]
        i += n
