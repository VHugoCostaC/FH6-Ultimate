"""PI estimate for a modified build, from the accessible data only (doc 11). Always labelled ESTIMATED.

Model (fitted on every car's stock values at run time, so it follows the imported data):

    PI ≈ a + b·ln(power) + c·ln(mass) + d·lat_g_60 + e·lat_g_120 + f·AWD + g·FWD

A build keeps its car's stock PI as the anchor and only the power and mass terms move:

    PI_build ≈ PI_stock + b·ln(power_build / power_stock) + c·ln(mass_build / mass_stock)

What is and is not known about its error:
- Measured: the cross-car error of the model, leave-one-out over all cars (absolute PI, e.g. MAE ~38, p90 ~81 on the
  2026-11-30 data). Anchoring on the stock PI removes each car's own offset, so the error of a *change* should be smaller,
  but that has NOT been measured: no modified build has been read in game in enough numbers.
- The range given with each estimate covers (1) both torque-gain rules and (2) the 90 % uncertainty of the fitted b and
  c. It does not cover the model being wrong. It is a lower bound on the real uncertainty, and the UI says so.
- Not in the model at all: tyres, suspension, brakes, aero, gearing, drivetrain and body conversions. A build that
  changes them gets an estimate that ignores them, with the list of what was ignored.
"""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

VERSION = "pi-estimate-v1"
FEATURES = ("ln_power", "ln_mass", "lat_g_60", "lat_g_120", "awd", "fwd")
Z90 = 1.6449  # two-sided 90 %


@dataclass(frozen=True)
class Model:
    coef: tuple[float, ...]  # intercept first, then FEATURES
    cov: tuple[tuple[float, ...], ...]  # covariance of coef (sigma^2 (X'X)^-1)
    n: int
    loo_mae: float
    loo_p90: float
    version: str = VERSION

    @property
    def b_power(self) -> float:
        return self.coef[1]

    @property
    def b_mass(self) -> float:
        return self.coef[2]

    def delta(self, power_ratio: float, mass_ratio: float) -> tuple[float, float]:
        """PI change for these ratios, and the half-width of its 90 % range from the coefficients' uncertainty."""
        g = (math.log(power_ratio), math.log(mass_ratio))
        d = self.b_power * g[0] + self.b_mass * g[1]
        var = g[0] * g[0] * self.cov[1][1] + 2 * g[0] * g[1] * self.cov[1][2] + g[1] * g[1] * self.cov[2][2]
        return d, Z90 * math.sqrt(max(var, 0.0))

    @property
    def usable(self) -> bool:
        # More power must never lower the estimate and more mass never raise it, or the optimizer's bounds break.
        return self.b_power > 0 and self.b_mass < 0


def _row(power: float, mass: float, lat60: float, lat120: float | None, drive: str | None) -> list[float]:
    return [1.0, math.log(power), math.log(mass), lat60, lat120 if lat120 is not None else lat60,
            1.0 if drive == "AWD" else 0.0, 1.0 if drive == "FWD" else 0.0]  # fmt: skip


def _inverse(a: list[list[float]]) -> list[list[float]]:
    n = len(a)
    m = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            raise ValueError("singular matrix")
        m[col], m[piv] = m[piv], m[col]
        p = m[col][col]
        m[col] = [v / p for v in m[col]]
        for r in range(n):
            if r != col and m[r][col] != 0:
                f = m[r][col]
                m[r] = [vr - f * vc for vr, vc in zip(m[r], m[col], strict=True)]
    return [row[n:] for row in m]


def fit(rows: list[tuple[float, float, float, float, float | None, str | None]]) -> Model | None:
    """Least squares on (pi, power_kw, mass_kg, lat_g_60, lat_g_120, drive) rows. None if there is too little data."""
    data = [
        (r[0], _row(r[1], r[2], r[3], r[4], r[5])) for r in rows if r[1] and r[2] and r[1] > 0 and r[2] > 0
    ]
    k = len(FEATURES) + 1
    if len(data) < 5 * k:
        return None
    xtx = [[sum(x[i] * x[j] for _, x in data) for j in range(k)] for i in range(k)]
    xty = [sum(x[i] * y for y, x in data) for i in range(k)]
    try:
        inv = _inverse(xtx)
    except ValueError:
        return None
    coef = [sum(inv[i][j] * xty[j] for j in range(k)) for i in range(k)]
    errors: list[float] = []
    sse = 0.0
    for y, x in data:
        res = y - sum(c * v for c, v in zip(coef, x, strict=True))
        sse += res * res
        h = sum(x[i] * sum(inv[i][j] * x[j] for j in range(k)) for i in range(k))
        errors.append(abs(res / (1 - h)))  # leave-one-out residual, exact for least squares
    sigma2 = sse / (len(data) - k)
    errors.sort()
    return Model(
        coef=tuple(coef),
        cov=tuple(tuple(sigma2 * v for v in row) for row in inv),
        n=len(data),
        loo_mae=sum(errors) / len(errors),
        loo_p90=errors[min(len(errors) - 1, int(0.9 * len(errors)))],
    )


_cache: dict[tuple[str, int | None], Model | None] = {}


def model_for(conn: sqlite3.Connection) -> Model | None:
    """The model fitted on the current import (cached per database and import run)."""
    run = conn.execute("SELECT max(import_run_id) FROM car").fetchone()[0]
    db = conn.execute("PRAGMA database_list").fetchone()[2]
    key = (db, run)
    if key not in _cache:
        rows = conn.execute(
            "SELECT pi, power_kw, mass_kg, lat_g_60, lat_g_120, drive FROM car "
            "WHERE pi IS NOT NULL AND power_kw > 0 AND mass_kg > 0 AND lat_g_60 IS NOT NULL"
        ).fetchall()
        m = fit([tuple(r) for r in rows])
        _cache[key] = m if m is not None and m.usable else None
    return _cache[key]
