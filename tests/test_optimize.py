"""Optimizer: branch-and-bound must equal brute force, and every label must be honest (doc 10)."""

from __future__ import annotations

import random
from typing import Any

import pytest

from fh6.engine.fingerprint import fingerprint
from fh6.engine.model import BuildSpec, CarTree, Conversion, Option, Slot, StockCar
from fh6.engine.resolve import resolve
from fh6.optimize.run import EXHAUSTIVE, INCOMPLETE, Request, RequestError, _scorer, optimize
from fh6.optimize.search import (
    ADDITIVE,
    MULTIPLICATIVE,
    Item,
    Limits,
    Shared,
    Totals,
    brute_force,
    dominance,
    search,
)

CLASSES = [("D", 400), ("C", 500), ("B", 600), ("A", 700), ("S1", 800), ("S2", 900), ("X", 999)]


def random_slots(rng: random.Random, n: int, m: int) -> list[list[Item]]:
    slots: list[list[Item]] = []
    key = 0
    for _ in range(n):
        items = [Item(key, 0.0, 0.0, 0.0)]  # stock
        key += 1
        for _ in range(rng.randint(1, m)):
            items.append(
                Item(
                    key,
                    rng.choice([0.0, 0.0, rng.uniform(-2, 12)]),
                    rng.choice([0.0, rng.uniform(-40, 25)]),
                    float(rng.choice([0, 500, 1000, 2500, 8000, 15000])),
                )
            )
            key += 1
        slots.append(items)
    return slots


def run_search(
    slots: list[list[Item]], base: Totals, rule: str, objective: str, limits: Limits, k: int
) -> list[Any]:
    shared = Shared(k, 10_000_000)
    pruned = [dominance(s)[0] for s in slots]
    search(pruned, base, rule, _scorer(objective, 200.0), limits, shared, None)
    assert shared.stats.complete
    return [f.score for f, _ in shared.results()]


def rounded(scores: list[Any]) -> list[tuple[float, ...]]:
    return [tuple(round(v, 6) for v in t) for t in scores]


@pytest.mark.parametrize("seed", range(40))
def test_branch_and_bound_equals_brute_force(seed: int) -> None:
    rng = random.Random(seed)
    slots = random_slots(rng, rng.randint(1, 6), 4)
    base = Totals(rng.choice([0.0, 5.0]), 1.0, 1400.0, 0.0)
    objective = rng.choice(["max_power", "max_power_to_weight", "min_weight"])
    rule = rng.choice([ADDITIVE, MULTIPLICATIVE])
    limits = Limits(
        budget_cr=rng.choice([None, 5000.0, 20000.0]),
        max_mass_kg=rng.choice([None, 1400.0, 1380.0]),
        min_factor=rng.choice([None, 1.05]),
    )
    k = rng.choice([1, 3, 10])
    score = _scorer(objective, 200.0)
    got = run_search(slots, base, rule, objective, limits, k)
    every = brute_force(slots, base, rule, score, limits, 1)
    efficient = brute_force([dominance(s)[0] for s in slots], base, rule, score, limits, k)
    # The best result is the optimum over every build, dominated parts included.
    assert rounded(got[:1]) == rounded(every[:1])
    # The ranked list is the top K among builds with no dominated part.
    assert rounded(got) == rounded(efficient)


def correlated_slots(rng: random.Random, n: int, m: int) -> list[list[Item]]:
    """Options where nothing dominates: each level costs more and gains more or weighs less (the hard case)."""
    out: list[list[Item]] = []
    key = 0
    for _ in range(n):
        items = [Item(key, 0.0, 0.0, 0.0)]
        key += 1
        g = rng.random() < 0.6
        for lvl in range(1, m + 1):
            items.append(
                Item(
                    key,
                    lvl * rng.uniform(1, 4) if g else 0.0,
                    -lvl * rng.uniform(0, 8),
                    lvl * rng.uniform(300, 3000),
                )
            )
            key += 1
        out.append(items)
    return out


@pytest.mark.parametrize("seed", range(30))
def test_budget_bound_equals_brute_force(seed: int) -> None:
    rng = random.Random(1000 + seed)
    slots = correlated_slots(rng, rng.randint(2, 6), 3)
    base = Totals(0.0, 1.0, 1400.0, rng.choice([0.0, 1234.5]))
    objective = rng.choice(["max_power", "max_power_to_weight", "min_weight"])
    rule = rng.choice([ADDITIVE, MULTIPLICATIVE])
    limits = Limits(
        budget_cr=rng.choice([0.0, 2000.0, 7777.7, 15000.0]), max_mass_kg=rng.choice([None, 1390.0])
    )
    k = rng.choice([1, 5])
    got = run_search(slots, base, rule, objective, limits, k)
    score = _scorer(objective, 200.0)
    assert rounded(got[:1]) == rounded(brute_force(slots, base, rule, score, limits, 1))
    efficient = [dominance(s)[0] for s in slots]
    assert rounded(got) == rounded(brute_force(efficient, base, rule, score, limits, k))


def test_dominance_keeps_the_first_of_identical_options() -> None:
    items = [Item(1, 0, 0, 0), Item(2, 5, 0, 1000), Item(3, 5, 0, 1000), Item(4, 4, 1, 2000)]
    kept, eq = dominance(items)
    assert [i.key for i in kept] == [1, 2]
    assert eq == {3: 2}


def test_node_limit_makes_the_result_incomplete() -> None:
    rng = random.Random(1)
    slots = [dominance(s)[0] for s in random_slots(rng, 8, 5)]
    shared = Shared(5, 50)
    search(slots, Totals(0, 1, 1400, 0), ADDITIVE, _scorer("max_power", 200.0), Limits(20000), shared, None)
    assert not shared.stats.complete


# ---- the request layer, on a small car built in memory ----------------------------------------------------------


def opt(i: int, name: str, stock: bool = False, price: float | None = None, mass: float | None = None,
        gain: str | None = None) -> Option:  # fmt: skip
    return Option(i, i, name, None, stock, price, mass, None, {"Torque gain": gain} if gain else {})


def car_tree() -> CarTree:
    car = StockCar(
        9001, "Test Car", 520, "B", 1400.0, 52.0, 200.0, 268.2, 400.0, 295.0, 6500, 4500, (), (), ()
    )  # fmt: skip
    base = (
        Slot("Engine", "Intake", "intake", "engine", (
            opt(1, "Stock Intake", True), opt(2, "Street Intake", price=1000, mass=-1, gain="+3%"),
            opt(3, "Race Intake", price=4000, mass=-2, gain="+6%"))),
        Slot("Engine", "Exhaust", "exhaust", "engine", (
            opt(4, "Stock Exhaust", True), opt(5, "Race Exhaust", price=3000, mass=-6, gain="+5%"),
            opt(6, "Same Race Exhaust", price=3000, mass=-6, gain="+5%"))),
        Slot("Platform", "Weight Reduction", "wr", "platform", (
            opt(7, "Stock WR", True), opt(8, "Race WR", price=8000, mass=-60))),
        Slot("Tires", "Compound", "tires", "tires", (
            opt(9, "Stock Tires", True), opt(10, "Race Tires", price=4000, mass=2))),
        Slot("Engine", "Intake Manifold", "manifold", "engine", (
            opt(11, "Stock Manifold", True), opt(12, "Race Manifold", price=2000, gain="+2%"))),
    )  # fmt: skip
    turbo = (
        Slot("Engine", "Turbo", "turbo", "engine", (
            opt(20, "Street Turbo", price=5000, mass=10, gain="+20%"), opt(21, "Race Turbo", price=12000, mass=12, gain="+35%"))),
    )  # fmt: skip
    conversions = {
        "aspiration": (
            Conversion(30, "aspiration", "Naturally Aspirated", True, None, None, {}, (base[4],)),
            Conversion(31, "aspiration", "Single Turbo", False, 3000, 15, {}, turbo),
        ),
        "engine": (
            Conversion(40, "engine", "Stock Engine", True, None, None, {}, ()),
            Conversion(41, "engine", "V8 Swap", False, 20000, 80, {}, ()),
        ),
    }
    return CarTree(car, base, conversions)


def req(**kw: Any) -> Request:
    kw.setdefault("start", BuildSpec(9001))
    kw.setdefault("objective", "max_power")
    return Request(**kw)


def test_max_power_picks_the_best_gain_parts_under_both_rules() -> None:
    out = optimize(car_tree(), req(), {}, CLASSES)
    assert out["scope"]["free_slots"] == ["Intake", "Exhaust", "Intake Manifold", "Turbo"]
    assert [r["rule"] for r in out["runs"]] == ["additive", "multiplicative"]
    for run in out["runs"]:
        assert run["status"] == EXHAUSTIVE
        best = run["results"][0]
        assert {c["what"]: c["name"] for c in best["changes"]} == {
            "Intake": "Race Intake",
            "Exhaust": "Race Exhaust",
            "Intake Manifold": "Race Manifold",
        }
        assert best["equivalent_options"] == {"Exhaust": ["Same Race Exhaust"]}
        assert best["pi"]["status"] == "UNKNOWN" and best["pi"]["within_limit"] is None
    assert out["rules_agree_on_best"] is True


def test_results_match_the_calculator_figures() -> None:
    tree = car_tree()
    out = optimize(tree, req(vary_conversions=["aspiration"], budget_cr=15000), {}, CLASSES)
    for run in out["runs"]:
        assert run["results"]
        for r in run["results"]:
            assert r["figures"]["cost"]["value"] <= 15000
            assert resolve(tree, BuildSpec(9001, r["spec"]["conversions"], r["spec"]["parts"])).valid
        # All gains here are positive, so the additive rule gives the low end and the multiplicative the high end.
        end = "low" if run["rule"] == "additive" else "high"
        power = [r["figures"]["power_kw"][end] or r["figures"]["power_kw"]["value"] for r in run["results"]]
        assert power == sorted(power, reverse=True)


def test_engine_swaps_are_not_evaluated_for_power() -> None:
    out = optimize(car_tree(), req(vary_conversions=["engine"]), {}, CLASSES)
    assert out["scope"]["conversion_sets"] == 1
    assert out["scope"]["not_evaluated"] == [
        {
            "conversions": {"engine": "V8 Swap"},
            "reason": "engine or motor swap: the source has no output for it",
        }
    ]
    # Weight does not need the engine's output, so the swap is searched.
    out = optimize(car_tree(), req(objective="min_weight", vary_conversions=["engine"]), {}, CLASSES)
    assert out["scope"]["conversion_sets"] == 2 and out["runs"][0]["rule"] is None


def test_min_weight_frees_mass_slots_and_picks_the_lightest() -> None:
    out = optimize(car_tree(), req(objective="min_weight"), {}, CLASSES)
    assert out["scope"]["free_slots"] == ["Intake", "Exhaust", "Weight Reduction", "Compound", "Turbo"]
    best = out["runs"][0]["results"][0]
    assert best["figures"]["mass"]["value"] == 1400 - 2 - 6 - 60
    assert "Compound" not in {c["what"] for c in best["changes"]}  # heavier tyres are never picked for weight


def test_pi_limit_uses_only_known_pi() -> None:
    tree = car_tree()
    best = optimize(tree, req(top_k=1), {}, CLASSES)["runs"][0]["results"][0]
    # Once the best build is measured over the limit, it is excluded and the next one comes up, still unconfirmed.
    measured = {best["fingerprint"]: 560}
    out = optimize(tree, req(top_k=3, pi_limit=550), measured, CLASSES)
    run = out["runs"][0]
    assert best["fingerprint"] not in [r["fingerprint"] for r in run["results"]]
    assert run["stats"]["rejected"] >= 1
    assert all(r["pi"]["status"] == "UNKNOWN" for r in run["results"])
    # Measured under the limit: the result is MEASURED and confirmed within it.
    out = optimize(tree, req(top_k=1, pi_limit=600), measured, CLASSES)
    r = out["runs"][0]["results"][0]
    assert r["pi"]["status"] == "MEASURED" and r["pi"]["pi"] == 560 and r["pi"]["within_limit"] is True


def test_stock_pi_over_the_limit_excludes_the_stock_build() -> None:
    out = optimize(
        car_tree(), req(objective="min_weight", free_slots=["Compound"], pi_limit=500), {}, CLASSES
    )
    # The only efficient build is stock (Race Tires are heavier and cost more), and stock PI 520 > 500.
    assert out["runs"][0]["results"] == []
    out = optimize(car_tree(), req(objective="min_weight", free_slots=["Compound"]), {}, CLASSES)
    r = out["runs"][0]["results"][0]
    assert r["is_stock"] and r["pi"]["status"] == "STOCK" and r["pi"]["pi"] == 520


def test_fixed_slots_keep_the_users_choice() -> None:
    out = optimize(car_tree(), req(start=BuildSpec(9001, {}, {"Compound": 10})), {}, CLASSES)
    best = out["runs"][0]["results"][0]
    assert {"what": "Compound", "name": "Race Tires"} in best["changes"]


def test_a_slot_with_no_stock_option_is_chosen_by_the_optimizer() -> None:
    out = optimize(
        car_tree(),
        req(start=BuildSpec(9001, {"aspiration": 31}), free_slots=["Intake"]),
        {},
        CLASSES,
    )
    best = out["runs"][0]["results"][0]
    assert {"what": "Turbo", "name": "Race Turbo"} in best["changes"]


def test_bad_requests() -> None:
    with pytest.raises(RequestError):
        optimize(car_tree(), req(objective="fastest"), {}, CLASSES)
    with pytest.raises(RequestError):
        optimize(car_tree(), req(free_slots=["Nope"]), {}, CLASSES)
    with pytest.raises(RequestError):
        optimize(car_tree(), req(vary_conversions=["wings"]), {}, CLASSES)


def test_incomplete_is_labelled() -> None:
    out = optimize(car_tree(), req(node_limit=3), {}, CLASSES)
    assert out["runs"][0]["status"] == INCOMPLETE


def test_fingerprint_matches_the_calculator() -> None:
    tree = car_tree()
    r = optimize(tree, req(top_k=1), {}, CLASSES)["runs"][0]["results"][0]
    spec = BuildSpec(9001, r["spec"]["conversions"], r["spec"]["parts"])
    assert r["fingerprint"] == fingerprint(9001, resolve(tree, spec))
