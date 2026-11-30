"""PI of a build: measurement first, and never an unlabelled estimate.

v0 (this file): if this exact build (same parts fingerprint) has an in-game observation, its PI is MEASURED. A build
with no non-stock part and no conversion has the car's stock PI (game data as stated by the source). Anything else is
UNKNOWN: there is no estimator yet, because an estimate's error can only be measured against in-game builds (doc 03 §4.2,
doc 05). Once enough builds are measured, an estimator can be fitted and must report its measured error.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fh6.engine.model import CarTree
from fh6.engine.resolve import Resolved

MEASURED, STOCK, UNKNOWN = "MEASURED", "STOCK", "UNKNOWN"


@dataclass
class PIResult:
    status: str
    pi: int | None
    class_code: str | None
    note: str
    observation: dict[str, Any] | None = None


def is_stock_build(r: Resolved) -> bool:
    return all(c.is_stock for c in r.conversions.values()) and all(o.is_stock for o in r.choices.values())


def class_for(pi: int, classes: list[tuple[str, int]]) -> str | None:
    for code, max_pi in sorted(classes, key=lambda c: c[1]):
        if pi <= max_pi:
            return code
    return None


def build_pi(
    tree: CarTree, r: Resolved, measured: dict[str, Any] | None, classes: list[tuple[str, int]]
) -> PIResult:
    if measured is not None:
        pi = int(measured["value"])
        return PIResult(
            MEASURED, pi, class_for(pi, classes), f"Measured in game ({measured['method']}).", measured
        )
    if is_stock_build(r):
        return PIResult(
            STOCK, tree.car.pi, tree.car.class_code, "Stock car: the game's stock PI as stated by the source."
        )
    return PIResult(
        UNKNOWN,
        None,
        None,
        "Not known for this build. Save it and enter the PI shown in game (or capture it with Data Out).",
    )
