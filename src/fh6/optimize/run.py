"""Build optimizer (Phase 5): turns a car's upgrade tree and a request into branch-and-bound searches (search.py).

What it can and cannot claim (doc 10):
- It optimises only what the engine models: peak power (via 'Torque gain'), weight and cost. Grip, aero, handling and
  the ratings are not modelled, so slots whose effect is mainly there (tyres, suspension, brakes, aero...) are left as
  the user set them unless the user frees them, and then they are chosen on weight and cost alone.
- How several 'Torque gain' values combine is not verified (doc 08 §1), so a power objective is searched once per rule
  and both answers are returned.
- PI is never estimated. A result's PI is MEASURED (this exact build was read in game), STOCK, or UNKNOWN. A PI limit
  is enforced only where the PI is known; every other result is labelled 'PI not confirmed'.
"""

from __future__ import annotations

import itertools
import math
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, cast

from fh6.engine import effects
from fh6.engine.fingerprint import fingerprint, fingerprint_names
from fh6.engine.model import CONVERSION_KINDS, BuildSpec, CarTree, Conversion, Option, Slot
from fh6.engine.pi import build_pi, is_stock_build
from fh6.engine.resolve import resolve
from fh6.optimize.search import (
    ADDITIVE,
    MULTIPLICATIVE,
    Item,
    Limits,
    Score,
    Shared,
    Totals,
    dominance,
    search,
)
from fh6.pipeline.validate.milleni import parse_percent

VERSION = "optimizer-v1"
OBJECTIVES = ("max_power", "max_power_to_weight", "min_weight")
POWER_OBJECTIVES = ("max_power", "max_power_to_weight")
EXHAUSTIVE, INCOMPLETE = "EXHAUSTIVE", "INCOMPLETE"


class RequestError(ValueError):
    """The request cannot be searched (bad slot or kind, or the car lacks a figure the objective needs)."""


@dataclass
class Request:
    objective: str
    start: BuildSpec  # fixed slots and conversions come from here (missing = stock)
    free_slots: list[str] | None = None  # None = the objective's default (slot_catalog)
    vary_conversions: list[str] = field(default_factory=list)
    budget_cr: float | None = None
    max_mass_kg: float | None = None
    min_power_kw: float | None = None
    pi_limit: int | None = None
    top_k: int = 10
    node_limit: int = 2_000_000


def _gain(attrs: dict[str, Any]) -> float:
    return parse_percent(attrs.get("Torque gain")) or 0.0


def _item(o: Option) -> Item:
    if o.is_stock:  # the engine counts only non-stock parts (effects._picked)
        return Item(o.id, 0.0, 0.0, 0.0)
    return Item(o.id, _gain(o.attrs), o.mass_kg or 0.0, o.price_cr or 0.0)


def slot_catalog(tree: CarTree) -> list[dict[str, Any]]:
    """Every slot type the car can have (base tree and every conversion's sub-tree), with what the engine models."""
    seen: dict[str, dict[str, Any]] = {}

    def add(s: Slot, origin: str | None) -> None:
        d = seen.setdefault(
            s.slot_type,
            {"slot_type": s.slot_type, "area": s.area, "origins": [], "has_gain": False, "has_mass": False},
        )
        if origin not in d["origins"]:
            d["origins"].append(origin)
        d["has_gain"] |= any(_gain(o.attrs) != 0 for o in s.options if not o.is_stock)
        d["has_mass"] |= any((o.mass_kg or 0) != 0 for o in s.options if not o.is_stock)

    for s in tree.base:
        add(s, None)
    for kind in CONVERSION_KINDS:
        for c in tree.conversions.get(kind, ()):
            for s in c.sub_tree:
                add(s, kind)
    return list(seen.values())


def default_free(objective: str, catalog: list[dict[str, Any]]) -> list[str]:
    if objective == "max_power":
        return [d["slot_type"] for d in catalog if d["has_gain"]]
    if objective == "max_power_to_weight":
        return [d["slot_type"] for d in catalog if d["has_gain"] or d["has_mass"]]
    return [d["slot_type"] for d in catalog if d["has_mass"]]


def _scorer(objective: str, stock_kw: float | None) -> Callable[[Totals, str], Score | None]:
    def score(t: Totals, rule: str) -> Score | None:
        if objective == "min_weight":
            return (-t.mass, -t.cost)
        assert stock_kw is not None
        power = stock_kw * t.factor(rule)
        if objective == "max_power":
            return (power, -t.cost, -t.mass)
        if t.mass <= 0:  # only reachable in an optimistic bound; never prune on it
            return (math.inf, -t.cost, -t.mass)
        return (power / t.mass, -t.cost, -t.mass)

    return score


@dataclass
class _Combo:
    conversions: dict[str, Conversion]  # kind -> chosen entry (stock included)
    free: list[Slot]
    free_items: list[list[Item]]
    fixed: dict[str, Option]  # slot type -> option for every non-free slot
    equivalent: dict[str, dict[int, int]]  # slot type -> dropped option id -> kept option id
    base: Totals


def _combos(
    tree: CarTree, req: Request, free: set[str], power: bool
) -> tuple[list[_Combo], list[dict[str, Any]]]:
    choices: list[list[Conversion | None]] = []
    kinds = [k for k in CONVERSION_KINDS if tree.conversions.get(k)]
    for k in kinds:
        entries = list(tree.conversions[k])
        if k in req.vary_conversions:
            choices.append(list(entries))
        else:
            want = req.start.conversions.get(k)
            pick = next((c for c in entries if c.id == want), None) or next(
                (c for c in entries if c.is_stock), None
            )
            choices.append([pick])
    combos: list[_Combo] = []
    skipped: list[dict[str, Any]] = []
    stock_mass = tree.car.mass_kg or 0.0
    for picks in itertools.product(*choices):
        conv = {k: c for k, c in zip(kinds, picks, strict=True) if c is not None}
        names = {k: c.name for k, c in conv.items() if not c.is_stock}
        if power and any(k in ("engine", "motor") and not c.is_stock for k, c in conv.items()):
            skipped.append(
                {"conversions": names, "reason": "engine or motor swap: the source has no output for it"}
            )
            continue
        r = resolve(tree, BuildSpec(tree.car.car_id, {k: c.id for k, c in conv.items()}, {}))
        if any(p.code.startswith("conversion.") and p.level == "error" for p in r.problems):
            skipped.append({"conversions": names, "reason": "; ".join(p.message for p in r.problems)})
            continue
        gain_sum, gain_prod, mass, cost = 0.0, 1.0, stock_mass, 0.0
        for c in conv.values():
            if not c.is_stock:
                g = _gain(c.attrs)
                gain_sum, gain_prod = gain_sum + g, gain_prod * (1 + g / 100)
                mass += c.mass_kg or 0.0
                cost += c.price_cr or 0.0
        fixed: dict[str, Option] = {}
        free_slots: list[Slot] = []
        for s in r.slots:
            want_id = req.start.parts.get(s.slot_type)
            pick_o = next((o for o in s.options if o.id == want_id), None) or s.stock
            if (
                s.slot_type in free or pick_o is None
            ):  # a slot with no stock option and no choice must be chosen
                free_slots.append(s)
                continue
            fixed[s.slot_type] = pick_o
            it = _item(pick_o)
            gain_sum, gain_prod = gain_sum + it.gain, gain_prod * (1 + it.gain / 100)
            mass, cost = mass + it.mass, cost + it.cost
        items: list[list[Item]] = []
        equivalent: dict[str, dict[int, int]] = {}
        for s in free_slots:
            kept, eq = dominance([_item(o) for o in s.options])
            items.append(kept)
            equivalent[s.slot_type] = eq
        combos.append(
            _Combo(conv, free_slots, items, fixed, equivalent, Totals(gain_sum, gain_prod, mass, cost))
        )
    return combos, skipped


def optimize(
    tree: CarTree,
    req: Request,
    measured_pi: dict[str, int],
    classes: list[tuple[str, int]],
) -> dict[str, Any]:
    """Run the search. `measured_pi` maps a parts fingerprint to the latest PI read in game for it."""
    car = tree.car
    if req.objective not in OBJECTIVES:
        raise RequestError(f"Unknown objective '{req.objective}'")
    bad = [k for k in req.vary_conversions if k not in CONVERSION_KINDS]
    if bad:
        raise RequestError(f"Unknown conversion kind(s): {bad}")
    catalog = slot_catalog(tree)
    known = {d["slot_type"] for d in catalog}
    free_list = default_free(req.objective, catalog) if req.free_slots is None else list(req.free_slots)
    unknown = [s for s in free_list if s not in known]
    if unknown:
        raise RequestError(f"Not a slot of this car: {unknown}")
    power = req.objective in POWER_OBJECTIVES or req.min_power_kw is not None
    if power and car.power_kw is None:
        raise RequestError("The source has no stock power for this car, so power cannot be optimised.")
    if (req.objective != "max_power" or req.max_mass_kg is not None) and car.mass_kg is None:
        raise RequestError("The source has no stock weight for this car, so weight cannot be optimised.")
    if not 1 <= req.top_k <= 50:
        raise RequestError("top_k must be between 1 and 50")

    started = time.perf_counter()
    combos, skipped = _combos(tree, req, set(free_list), power)
    min_factor = req.min_power_kw / car.power_kw if req.min_power_kw is not None and car.power_kw else None
    limits = Limits(req.budget_cr, req.max_mass_kg, min_factor)
    score = _scorer(req.objective, car.power_kw)
    rules = [ADDITIVE, MULTIPLICATIVE] if power else [ADDITIVE]

    runs: list[dict[str, Any]] = []
    for rule in rules:
        shared = Shared(req.top_k, req.node_limit)
        t0 = time.perf_counter()
        for combo in combos:
            search(
                combo.free_items, combo.base, rule, score, limits, shared, combo,
                accept=_pi_filter(tree, combo, req.pi_limit, measured_pi),
            )  # fmt: skip
            if not shared.stats.complete:
                break
        results = [
            _result(tree, cast(_Combo, c), f.choice, measured_pi, classes, req.pi_limit)
            for f, c in shared.results()
        ]
        for i, r in enumerate(results, 1):
            r["rank"] = i
        runs.append(
            {
                "rule": rule if power else None,
                "status": EXHAUSTIVE if shared.stats.complete else INCOMPLETE,
                "stats": {**asdict(shared.stats), "seconds": round(time.perf_counter() - t0, 3)},
                "results": results,
            }
        )
    best = [run["results"][0]["fingerprint"] if run["results"] else None for run in runs]
    return {
        "version": VERSION,
        "car": {"id": car.car_id, "name": car.name, "pi": car.pi, "class_code": car.class_code},
        "objective": req.objective,
        "limits": {
            "budget_cr": req.budget_cr,
            "max_mass_kg": req.max_mass_kg,
            "min_power_kw": req.min_power_kw,
            "pi_limit": req.pi_limit,
        },
        "scope": {
            "free_slots": free_list,
            "slot_catalog": catalog,
            "vary_conversions": req.vary_conversions,
            "conversion_sets": len(combos),
            "not_evaluated": skipped,
            "unpriced_options": sorted(
                {
                    f"{s.slot_type}: {o.name}"
                    for c in combos
                    for s in c.free
                    for o in s.options
                    if not o.is_stock and o.price_cr is None
                }
            ),  # fmt: skip
        },
        "runs": runs,
        "rules_agree_on_best": best[0] == best[1] if len(best) == 2 else None,
        "seconds": round(time.perf_counter() - started, 3),
    }


def _names(
    combo: _Combo, choice: tuple[int, ...]
) -> tuple[dict[str, int], dict[str, int], list[tuple[str, str]], list[tuple[str, str]]]:
    conv_ids = {k: c.id for k, c in combo.conversions.items()}
    parts: dict[str, int] = {}
    part_names: list[tuple[str, str]] = []
    for t, o in combo.fixed.items():
        if not o.is_stock:
            parts[t] = o.id
            part_names.append((t, o.name))
    for s, oid in zip(combo.free, choice, strict=True):
        o = next(o for o in s.options if o.id == oid)
        if not o.is_stock:
            parts[s.slot_type] = o.id
            part_names.append((s.slot_type, o.name))
    conv_names = [(k, c.name) for k, c in combo.conversions.items() if not c.is_stock]
    return conv_ids, parts, conv_names, part_names


def _pi_filter(
    tree: CarTree, combo: _Combo, limit: int | None, measured_pi: dict[str, int]
) -> Callable[[tuple[int, ...]], bool] | None:
    """Refuse a build whose PI is known and over the limit. A build with unknown PI is never refused."""
    if limit is None:
        return None

    def accept(choice: tuple[int, ...]) -> bool:
        _, parts, conv_names, part_names = _names(combo, choice)
        known = measured_pi.get(fingerprint_names(tree.car.car_id, conv_names, part_names))
        if known is None and not conv_names and not part_names:
            known = tree.car.pi
        return known is None or known <= limit

    return accept


def _result(
    tree: CarTree,
    combo: _Combo,
    choice: tuple[int, ...],
    measured_pi: dict[str, int],
    classes: list[tuple[str, int]],
    limit: int | None,
) -> dict[str, Any]:
    conv_ids, parts, _, _ = _names(combo, choice)
    spec = BuildSpec(tree.car.car_id, conv_ids, parts)
    r = resolve(tree, spec)
    if not r.valid:  # the search only builds from resolved slots, so this is a bug, not a data case
        raise RuntimeError(f"Optimizer produced an invalid build: {[p.message for p in r.problems]}")
    sha = fingerprint(tree.car.car_id, r)
    m = measured_pi.get(sha)
    pi = build_pi(tree, r, {"value": m, "method": "in game"} if m is not None else None, classes)
    out = effects.output(tree, r)
    eq: dict[str, list[str]] = {}
    for s in combo.free:
        chosen = r.choices[s.slot_type].id
        same = [o.name for o in s.options if combo.equivalent[s.slot_type].get(o.id) == chosen]
        if same:
            eq[s.slot_type] = same
    return {
        "spec": {"car_id": spec.car_id, "conversions": spec.conversions, "parts": spec.parts},
        "fingerprint": sha,
        "is_stock": is_stock_build(r),
        "changes": [
            {"what": f"{k} conversion", "name": c.name} for k, c in r.conversions.items() if not c.is_stock
        ]
        + [{"what": t, "name": o.name} for t, o in r.choices.items() if not o.is_stock],
        "figures": {
            "cost": asdict(effects.cost(r)),
            "mass": asdict(effects.mass(tree, r)),
            "torque_nm": asdict(out["torque_nm"]),
            "power_kw": asdict(out["power_kw"]),
        },
        "pi": {
            **asdict(pi),
            "within_limit": None if limit is None or pi.pi is None else pi.pi <= limit,
        },
        "equivalent_options": eq,
        "problems": [asdict(p) for p in r.problems],
    }
