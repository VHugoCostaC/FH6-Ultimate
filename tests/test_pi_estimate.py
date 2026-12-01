"""PI estimator: fit, leave-one-out error, labels, and the optimizer's PI cap (doc 11)."""

from __future__ import annotations

import math
import random
from typing import Any

import pytest
from test_optimize import CLASSES, car_tree, correlated_slots, req, rounded

from fh6.engine.model import BuildSpec
from fh6.engine.pi import build_pi
from fh6.engine.pi_estimate import Model, fit
from fh6.engine.resolve import resolve
from fh6.optimize.run import _scorer, optimize
from fh6.optimize.search import (
    ADDITIVE,
    MULTIPLICATIVE,
    Limits,
    PiCap,
    Shared,
    Totals,
    brute_force,
    dominance,
    search,
)


def synthetic(
    n: int, noise: float, seed: int = 0
) -> list[tuple[float, float, float, float, float | None, str | None]]:
    rng = random.Random(seed)
    rows: list[Any] = []
    for _ in range(n):
        p, m = rng.uniform(60, 600), rng.uniform(900, 2200)
        lat = rng.uniform(0.75, 1.2)
        drive = rng.choice(["RWD", "AWD", "FWD"])
        pi = 200 + 210 * math.log(p) - 150 * math.log(m) + 380 * lat + (18 if drive == "AWD" else 0)
        lat120 = lat - rng.uniform(0.0, 0.2)
        rows.append((pi + rng.gauss(0, noise), p, m, lat, lat120, drive))
    return rows


def test_fit_recovers_known_coefficients() -> None:
    m = fit(synthetic(400, 0.0))
    assert m is not None and m.usable
    assert m.b_power == pytest.approx(210, abs=1e-6) and m.b_mass == pytest.approx(-150, abs=1e-6)
    assert m.loo_mae < 1e-6


def test_leave_one_out_error_reflects_the_noise() -> None:
    m = fit(synthetic(600, 20.0, seed=3))
    assert m is not None
    assert 12 < m.loo_mae < 22  # the mean absolute value of N(0, 20) is about 16
    assert m.loo_p90 > m.loo_mae


def test_too_little_data_gives_no_model() -> None:
    assert fit(synthetic(10, 1.0)) is None


def model() -> Model:
    m = fit(synthetic(400, 5.0, seed=1))
    assert m is not None
    return m


def test_estimated_pi_is_labelled_with_range_and_error() -> None:
    tree = car_tree()
    r = resolve(tree, BuildSpec(9001, {}, {"Intake": 3, "Weight Reduction": 8, "Compound": 10}))
    pi = build_pi(tree, r, None, CLASSES, model(), 1400 - 2 - 60 + 2)
    assert pi.status == "ESTIMATED" and pi.pi is not None and pi.pi > 520
    assert pi.low is not None and pi.high is not None and pi.low <= pi.pi <= pi.high
    assert pi.typical_error is not None and pi.typical_error > 0
    assert pi.ignored == ["Compound: Race Tires"]  # tyres change grip, which the model does not have
    assert "Not measured in game" in pi.note
    # Measured and stock still win over the estimate.
    assert (
        build_pi(tree, r, {"value": 600, "method": "telemetry"}, CLASSES, model(), 1340).status == "MEASURED"
    )
    stock = resolve(tree, BuildSpec(9001))
    assert build_pi(tree, stock, None, CLASSES, model(), 1400).status == "STOCK"


def test_no_estimate_after_an_engine_swap() -> None:
    tree = car_tree()
    r = resolve(tree, BuildSpec(9001, {"engine": 41}, {}))
    assert build_pi(tree, r, None, CLASSES, model(), 1480).status == "UNKNOWN"


@pytest.mark.parametrize("seed", range(30))
def test_pi_cap_equals_brute_force(seed: int) -> None:
    rng = random.Random(500 + seed)
    slots = correlated_slots(rng, rng.randint(2, 6), 3)
    base = Totals(0.0, 1.0, 1400.0, 0.0)
    cap = PiCap(600, 210, -150, 1400, rng.choice([600, 610, 625, 650]))
    objective = rng.choice(["max_power", "max_power_to_weight", "min_weight"])
    rule = rng.choice([ADDITIVE, MULTIPLICATIVE])
    limits = Limits(budget_cr=rng.choice([None, 6000.0]), pi=cap)
    score = _scorer(objective, 200.0)
    shared = Shared(5, 10_000_000)
    efficient = [dominance(s, pi_limited=True)[0] for s in slots]
    search(efficient, base, rule, score, limits, shared, None)
    got = [f.score for f, _ in shared.results()]
    assert rounded(got) == rounded(brute_force(efficient, base, rule, score, limits, 5))
    assert rounded(got[:1]) == rounded(brute_force(slots, base, rule, score, limits, 1))


def test_optimizer_uses_the_estimate_for_a_class_limit() -> None:
    tree = car_tree()
    free = optimize(tree, req(top_k=1), {}, CLASSES, model())["runs"][0]["results"][0]
    assert free["pi"]["status"] == "ESTIMATED"
    limit = free["pi"]["pi"] - 5  # just under the best unconstrained build
    out = optimize(tree, req(top_k=5, pi_limit=limit), {}, CLASSES, model())
    assert out["pi_model"]["typical_error"] > 0
    for run in out["runs"]:
        assert run["results"] and run["status"] == "EXHAUSTIVE"
        for r in run["results"]:
            assert r["pi"]["status"] in ("ESTIMATED", "STOCK")
            assert r["pi"]["pi"] <= limit
            assert r["pi"]["limit_status"] in ("estimated_in", "near_limit", "confirmed_in")
            assert r["pi"]["within_limit"] in (None, True)  # an estimate never counts as confirmed


def test_a_measured_pi_overrides_the_estimate_in_the_filter() -> None:
    tree = car_tree()
    best = optimize(tree, req(top_k=1), {}, CLASSES, model())["runs"][0]["results"][0]
    limit = best["pi"]["pi"] - 5  # the estimate says over the limit...
    measured = {best["fingerprint"]: limit - 1}  # ...but the game said under it
    out = optimize(tree, req(top_k=1, pi_limit=limit), measured, CLASSES, model())
    r = out["runs"][0]["results"][0]
    assert r["fingerprint"] == best["fingerprint"]
    assert r["pi"]["status"] == "MEASURED" and r["pi"]["limit_status"] == "confirmed_in"
