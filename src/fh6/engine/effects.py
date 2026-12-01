"""Effects of a resolved build, each labelled with how far it can be trusted.

Labels:
- EXACT: arithmetic on source values with no assumption (the cost is the sum of the source's shop prices).
- ESTIMATED: a documented approximation (mass = stock mass + the parts' mass changes; the source itself reports this
  sum differs from the game by about 0.3 %).
- UNVERIFIED: depends on a rule not yet checked against the game (how several 'Torque gain' percentages combine).
  Both candidate rules are computed and shown as a range until in-game measurements settle it.
- NOT_COMPUTED: no data to compute it (e.g. output after an engine swap: the source has no curve for the new engine).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from fh6.engine.model import CarTree, Option
from fh6.engine.resolve import Resolved
from fh6.pipeline.validate.milleni import parse_percent

EXACT, ESTIMATED, UNVERIFIED, NOT_COMPUTED = "EXACT", "ESTIMATED", "UNVERIFIED", "NOT_COMPUTED"
SWAP_SLOTS = ("Engine Swap", "Motor and Battery Swap")
CONVERSION_AREA = "Body Kits and Conversions"  # slots that repeat the conversions as parts


@dataclass
class Figure:
    status: str
    value: float | None = None
    low: float | None = None  # for UNVERIFIED: the range spanned by the candidate rules
    high: float | None = None
    unit: str | None = None
    note: str = ""
    detail: dict[str, Any] = field(default_factory=dict)


def _picked(r: Resolved) -> list[tuple[str, str, float | None, float | None, dict[str, Any]]]:
    """(what, name, price, mass, attrs) for every non-stock choice: conversions and parts."""
    out = [
        (f"{k} conversion", c.name, c.price_cr, c.mass_kg, c.attrs)
        for k, c in r.conversions.items()
        if not c.is_stock
    ]
    out += [(t, o.name, o.price_cr, o.mass_kg, o.attrs) for t, o in r.choices.items() if not o.is_stock]
    return out


def cost(r: Resolved) -> Figure:
    items = _picked(r)
    missing = [f"{w}: {n}" for w, n, p, _, _ in items if p is None]
    total = sum(p for _, _, p, _, _ in items if p is not None)
    if missing:
        return Figure(
            ESTIMATED,
            total,
            unit="CR",
            note="Some parts have no price in the source; they count as 0.",
            detail={"no_price": missing},
        )
    return Figure(EXACT, total, unit="CR", note="Sum of the source's shop prices of the non-stock parts.")


def mass(tree: CarTree, r: Resolved) -> Figure:
    stock = tree.car.mass_kg
    if stock is None:
        return Figure(NOT_COMPUTED, unit="kg", note="The source has no stock weight for this car.")
    items = _picked(r)
    delta = sum(m for _, _, _, m, _ in items if m is not None)
    detail: dict[str, Any] = {"stock_kg": stock, "delta_kg": delta}
    wr = r.choices.get("Weight Reduction")
    if wr is not None and isinstance(wr.attrs.get("Total mass (kg)"), int | float):
        detail["weight_reduction_total_kg"] = wr.attrs["Total mass (kg)"]
    return Figure(
        ESTIMATED,
        stock + delta,
        unit="kg",
        note="Stock weight plus the parts' weight changes. The source reports this sum is within about 0.3 % "
        "of the game; not yet checked by us.",
        detail=detail,
    )


def torque_gains(r: Resolved) -> list[tuple[str, str, float]]:
    out: list[tuple[str, str, float]] = []
    for what, name, _, _, attrs in _picked(r):
        g = parse_percent(attrs.get("Torque gain"))
        if g is not None:
            out.append((what, name, g))
    return out


def output(tree: CarTree, r: Resolved) -> dict[str, Figure]:
    """Peak torque and power after 'Torque gain' upgrades, under both candidate combination rules."""
    car = tree.car
    swapped: list[str] = [
        k for k in ("engine", "motor") if k in r.conversions and not r.conversions[k].is_stock
    ]
    # The source also lists the swaps as parts of the base tree (area 'Body Kits and Conversions').
    swapped += [t for t in SWAP_SLOTS if t in r.choices and not r.choices[t].is_stock]
    if swapped:
        note = (
            f"Not computed: a {swapped[0]} swap is selected and the source has no torque curve for the new "
            "engine. Measure it in game."
        )
        return {
            "torque_nm": Figure(NOT_COMPUTED, unit="N·m", note=note),
            "power_kw": Figure(NOT_COMPUTED, unit="kW", note=note),
        }
    gains = torque_gains(r)
    additive = 1 + sum(g for *_, g in gains) / 100
    multiplicative = 1.0
    for *_, g in gains:
        multiplicative *= 1 + g / 100
    lo, hi = sorted((additive, multiplicative))
    note = (
        "Stock curve scaled by the parts' 'Torque gain'. Whether several gains add or multiply is not yet verified "
        "in game, so both are shown."
        if len(gains) > 1
        else "Stock curve scaled by the part's 'Torque gain' (assumed to scale the whole curve; not yet verified in game)."
        if gains
        else "No part with a 'Torque gain' is selected: stock figure."
    )
    detail = {
        "gains": [{"slot": w, "part": n, "percent": g} for w, n, g in gains],
        "factor_additive": additive,
        "factor_multiplicative": multiplicative,
    }
    status = UNVERIFIED if gains else EXACT
    out: dict[str, Figure] = {}
    for key, stock, unit in (("torque_nm", car.torque_nm, "N·m"), ("power_kw", car.power_kw, "kW")):
        if stock is None:
            out[key] = Figure(NOT_COMPUTED, unit=unit, note="The source has no stock figure.")
        elif not gains:
            out[key] = Figure(
                EXACT, stock, unit=unit, note="Stock figure from the source (game data as stated by it)."
            )
        else:
            out[key] = Figure(status, None, stock * lo, stock * hi, unit, note, detail)
    return out


def figures_dict(f: Figure) -> dict[str, Any]:
    return asdict(f)


def stock_parts(r: Resolved) -> dict[str, Option]:
    return {t: o for t, o in r.choices.items() if o.is_stock}
