"""PI of a build: measurement first, and never an unlabelled estimate.

Order: MEASURED (this exact build, by parts fingerprint, was read in game) > STOCK (no part or conversion changed: the
game's stock PI as stated by the source) > ESTIMATED (engine/pi_estimate.py, doc 11) > UNKNOWN (no estimate possible,
e.g. after an engine swap, whose output the source does not give).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from fh6.engine.effects import output
from fh6.engine.model import CarTree
from fh6.engine.pi_estimate import Model
from fh6.engine.resolve import Resolved
from fh6.pipeline.validate.milleni import parse_percent

MEASURED, STOCK, ESTIMATED, UNKNOWN = "MEASURED", "STOCK", "ESTIMATED", "UNKNOWN"
MODELLED_SLOTS = (
    "Weight Reduction",
)  # plus every part with a 'Torque gain': their effect is in the estimate


@dataclass
class PIResult:
    status: str
    pi: int | None
    class_code: str | None
    note: str
    observation: dict[str, Any] | None = None
    low: int | None = None  # ESTIMATED: range over both torque-gain rules and the fit's 90 % uncertainty
    high: int | None = None
    typical_error: float | None = None  # ESTIMATED: the model's measured cross-car error (leave-one-out MAE)
    ignored: list[str] = field(
        default_factory=list
    )  # ESTIMATED: changed parts whose effect the model does not have
    model: str | None = None


def is_stock_build(r: Resolved) -> bool:
    return all(c.is_stock for c in r.conversions.values()) and all(o.is_stock for o in r.choices.values())


def class_for(pi: int, classes: list[tuple[str, int]]) -> str | None:
    for code, max_pi in sorted(classes, key=lambda c: c[1]):
        if pi <= max_pi:
            return code
    return None


def ignored_changes(r: Resolved) -> list[str]:
    """Changed parts and conversions whose effect on PI the estimate does not include (their mass change is included)."""
    out = [
        f"{k} conversion: {c.name}" for k, c in r.conversions.items() if not c.is_stock and k != "aspiration"
    ]
    for t, o in r.choices.items():
        if o.is_stock or t in MODELLED_SLOTS or parse_percent(o.attrs.get("Torque gain")) is not None:
            continue
        out.append(f"{t}: {o.name}")
    return out


def estimate_pi(
    tree: CarTree, r: Resolved, model: Model | None, classes: list[tuple[str, int]], mass_kg: float | None
) -> PIResult | None:
    """ESTIMATED PI, or None when it cannot be estimated (no model, no stock figures, or an engine/motor swap)."""
    car = tree.car
    if model is None or car.pi is None or not car.power_kw or not car.mass_kg or not mass_kg or mass_kg <= 0:
        return None
    p = output(tree, r)["power_kw"]
    if p.status == "NOT_COMPUTED":
        return None
    lo_kw, hi_kw = (p.value, p.value) if p.value is not None else (p.low, p.high)
    if lo_kw is None or hi_kw is None:
        return None
    mass_ratio = mass_kg / car.mass_kg
    d_lo, u_lo = model.delta(lo_kw / car.power_kw, mass_ratio)
    d_hi, u_hi = model.delta(hi_kw / car.power_kw, mass_ratio)
    central = round(car.pi + (d_lo + d_hi) / 2)
    ignored = ignored_changes(r)
    note = (
        f"Estimated from the stock PI ({car.pi}) and the change in power and weight. Not measured in game. The model's "
        f"typical error across cars is {model.loo_mae:.0f} PI; its error on modified builds has not been measured."
    )
    if ignored:
        note += " The estimate does not include the effect of: " + "; ".join(ignored) + "."
    return PIResult(
        ESTIMATED,
        central,
        class_for(central, classes),
        note,
        low=math.floor(car.pi + min(d_lo - u_lo, d_hi - u_hi)),
        high=math.ceil(car.pi + max(d_lo + u_lo, d_hi + u_hi)),
        typical_error=round(model.loo_mae, 1),
        ignored=ignored,
        model=model.version,
    )


def build_pi(
    tree: CarTree,
    r: Resolved,
    measured: dict[str, Any] | None,
    classes: list[tuple[str, int]],
    model: Model | None = None,
    mass_kg: float | None = None,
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
    est = estimate_pi(tree, r, model, classes, mass_kg)
    if est is not None:
        return est
    return PIResult(
        UNKNOWN,
        None,
        None,
        "Not known for this build and cannot be estimated (e.g. an engine swap, whose output the source does not "
        "give). Save it and enter the PI shown in game, or capture it with Data Out.",
    )
