"""A stable fingerprint of a build's parts, used to match in-game observations to the exact build.

It uses names, not database ids, so it survives a re-import of the same source data: slot type + option name for each
non-stock part, kind + name for each non-stock conversion.
"""

from __future__ import annotations

import hashlib
import json

from fh6.engine.resolve import Resolved


def fingerprint(car_id: int, r: Resolved) -> str:
    return fingerprint_names(
        car_id,
        [(k, c.name) for k, c in r.conversions.items() if not c.is_stock],
        [(t, o.name) for t, o in r.choices.items() if not o.is_stock],
    )


def fingerprint_names(car_id: int, conversions: list[tuple[str, str]], parts: list[tuple[str, str]]) -> str:
    """Same fingerprint from names: non-stock conversions (kind, name) and non-stock parts (slot type, name)."""
    payload = json.dumps(
        {"car": car_id, "conversions": sorted(conversions), "parts": sorted(parts)},
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()
