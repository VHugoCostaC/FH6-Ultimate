"""Build optimizer endpoints. The search is fh6.optimize; this module only moves data."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from fh6.api.builds import SpecIn, _classes, _spec_from_saved, _tree, calculate
from fh6.api.cars import open_db
from fh6.engine.model import CONVERSION_KINDS, BuildSpec
from fh6.engine.pi_estimate import model_for
from fh6.optimize.run import OBJECTIVES, Request, RequestError, default_free, optimize, slot_catalog

router = APIRouter(tags=["optimize"])


class OptimizeIn(BaseModel):
    objective: str = "max_power"
    start: SpecIn
    free_slots: list[str] | None = None
    vary_conversions: list[str] = Field(default_factory=list)
    budget_cr: float | None = Field(default=None, ge=0)
    max_mass_kg: float | None = Field(default=None, gt=0)
    min_power_kw: float | None = Field(default=None, gt=0)
    pi_limit: int | None = Field(default=None, ge=100, le=999)
    top_k: int = Field(default=10, ge=1, le=50)
    node_limit: int = Field(default=2_000_000, ge=1, le=50_000_000)


def _measured_pi(conn: sqlite3.Connection, car_id: int) -> dict[str, int]:
    out: dict[str, int] = {}
    for sha, value in conn.execute(
        "SELECT o.parts_sha1, o.value FROM observation o JOIN build b ON b.id = o.build_id "
        "WHERE b.car_id = ? AND o.metric = 'pi' ORDER BY o.observed_at, o.id",
        (car_id,),
    ):
        out[sha] = int(value)  # later rows win
    return out


def _measured_builds(conn: sqlite3.Connection, car_id: int, limit: int | None) -> list[dict[str, Any]]:
    """Saved builds of this car whose current parts have a PI read in game: the only builds with a guaranteed PI."""
    out: list[dict[str, Any]] = []
    for (build_id,) in conn.execute(
        "SELECT id FROM build WHERE car_id = ? ORDER BY id", (car_id,)
    ).fetchall():
        b, spec, missing = _spec_from_saved(conn, build_id)
        if missing:
            continue
        calc = calculate(conn, spec)
        pi = calc["pi"]
        if not calc["valid"] or pi is None or pi["status"] != "MEASURED":
            continue
        out.append(
            {
                "build_id": build_id,
                "name": b["name"],
                "spec": {"car_id": spec.car_id, "conversions": spec.conversions, "parts": spec.parts},
                "pi": {
                    **pi,
                    "within_limit": None if limit is None else pi["pi"] <= limit,
                    "limit_status": None
                    if limit is None
                    else ("confirmed_in" if pi["pi"] <= limit else "confirmed_over"),
                },
                "figures": calc["figures"],
            }
        )
    return out


@router.get("/api/optimize/{car_id}/slots")
def optimize_slots(car_id: int) -> dict[str, Any]:
    with open_db() as conn:
        tree = _tree(conn, car_id)
    catalog = slot_catalog(tree)
    return {
        "car_id": car_id,
        "objectives": list(OBJECTIVES),
        "slots": catalog,
        "defaults": {o: default_free(o, catalog) for o in OBJECTIVES},
        "conversion_kinds": [
            {"kind": k, "entries": len(tree.conversions[k])}
            for k in CONVERSION_KINDS
            if tree.conversions.get(k)
        ],
        "stock": {"power_kw": tree.car.power_kw, "mass_kg": tree.car.mass_kg, "pi": tree.car.pi},
    }


@router.post("/api/optimize")
def run_optimize(body: OptimizeIn) -> dict[str, Any]:
    car_id = body.start.car_id
    with open_db() as conn:
        tree = _tree(conn, car_id)
        req = Request(
            objective=body.objective,
            start=BuildSpec(car_id, body.start.conversions, body.start.parts),
            free_slots=body.free_slots,
            vary_conversions=body.vary_conversions,
            budget_cr=body.budget_cr,
            max_mass_kg=body.max_mass_kg,
            min_power_kw=body.min_power_kw,
            pi_limit=body.pi_limit,
            top_k=body.top_k,
            node_limit=body.node_limit,
        )
        try:
            result = optimize(tree, req, _measured_pi(conn, car_id), _classes(conn), model_for(conn))
        except RequestError as e:
            raise HTTPException(400, str(e)) from e
        result["measured_builds"] = _measured_builds(conn, car_id, body.pi_limit)
    return result
