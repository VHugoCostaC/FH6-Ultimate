"""Build database endpoints ("All builds" page): one row per build, filtered and sorted in SQL."""

from __future__ import annotations

import json
import sqlite3
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from fh6.api.cars import _in, open_db
from fh6.builddb.generate import Params, generate, refresh_saved
from fh6.config import get_paths

router = APIRouter(prefix="/api/build-db", tags=["build database"])
Multi = Annotated[list[str] | None, Query()]

# Sort keys and their SQL. NULLs always sort last.
SORTS = {
    "name": "c.name",
    "year": "c.year",
    "make": "c.make",
    "pi": "b.pi",
    "class": "b.pi",
    "cost": "b.cost_cr",
    "mass": "b.mass_kg",
    # A power range (torque-gain rule not verified) sorts on its lower end.
    "power": "COALESCE(b.power_kw, b.power_kw_low)",
    "torque": "COALESCE(b.torque_nm, b.torque_nm_low)",
    "pw": "(COALESCE(b.power_kw, b.power_kw_low) / NULLIF(b.mass_kg, 0))",
    "upgrades": "b.upgrade_count",
    "displacement": "b.displacement_l",
    "drive": "b.drive",
    "type": "c.type",
    "tire": "b.tire_compound",
}

SELECT = (
    "SELECT b.*, c.name AS car_name, c.year, c.make, c.model, c.type, c.country, c.dlc, c.rarity, "
    "c.pi AS stock_pi, c.class_code AS stock_class, c.unobtainable "
    "FROM build_db b JOIN car c ON c.id = b.car_id"
)


def _where(
    q: str | None,
    cls: list[str] | None,
    drive: list[str] | None,
    type_: list[str] | None,
    make: list[str] | None,
    country: list[str] | None,
    tire: list[str] | None,
    source: str | None,
    car_id: int | None,
    pi_min: int | None,
    pi_max: int | None,
    max_cost: float | None,
    pi_status: list[str] | None,
) -> tuple[str, list[object]]:
    where: list[str] = []
    params: list[object] = []
    for word in (q or "").split():
        where.append("(c.name LIKE ? OR c.make LIKE ? OR c.model LIKE ? OR b.changes_json LIKE ?)")
        params.extend([f"%{word}%"] * 4)
    _in("b.class_code", cls, where, params)
    _in("b.drive", drive, where, params)
    _in("c.type", type_, where, params)
    _in("c.make", make, where, params)
    _in("c.country", country, where, params)
    _in("b.tire_compound", tire, where, params)
    _in("b.pi_status", pi_status, where, params)
    if source:
        where.append("b.source = ?")
        params.append(source)
    for col, op, val in (
        ("b.car_id", "=", car_id),
        ("b.pi", ">=", pi_min),
        ("b.pi", "<=", pi_max),
        ("b.cost_cr", "<=", max_cost),
    ):
        if val is not None:
            where.append(f"{col} {op} ?")
            params.append(val)
    return (f"WHERE {' AND '.join(where)}" if where else ""), params


def _row(r: sqlite3.Row) -> dict[str, Any]:
    d = dict(r)
    d["spec"] = json.loads(d.pop("spec_json"))
    d["changes"] = json.loads(d.pop("changes_json"))
    return d


def _last_run(conn: sqlite3.Connection) -> dict[str, Any] | None:
    r = conn.execute(
        "SELECT * FROM build_db_run WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if r is None:
        return None
    d = dict(r)
    d["params"] = json.loads(d.pop("params_json"))
    return d


@router.get("")
def list_builds(
    q: str | None = None,
    cls: Multi = None,
    drive: Multi = None,
    type: Multi = None,
    make: Multi = None,
    country: Multi = None,
    tire: Multi = None,
    pi_status: Multi = None,
    source: str | None = None,
    car_id: int | None = None,
    pi_min: int | None = None,
    pi_max: int | None = None,
    max_cost: float | None = None,
    sort: str = "pi",
    order: str = "desc",
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    if sort not in SORTS:
        raise HTTPException(400, f"sort must be one of {sorted(SORTS)}")
    if order not in ("asc", "desc"):
        raise HTTPException(400, "order must be asc or desc")
    limit = max(1, min(limit, 500))
    with open_db() as conn:
        refresh_saved(conn)
        w, params = _where(
            q, cls, drive, type, make, country, tire, source, car_id, pi_min, pi_max, max_cost, pi_status
        )
        expr = SORTS[sort]
        order_sql = f"{expr} IS NULL, {expr} {order.upper()}, c.name, b.rank, b.id"
        total = conn.execute(
            f"SELECT count(*) FROM build_db b JOIN car c ON c.id = b.car_id {w}", params
        ).fetchone()[0]
        total_all = conn.execute("SELECT count(*) FROM build_db").fetchone()[0]
        items = [
            _row(r)
            for r in conn.execute(
                f"{SELECT} {w} ORDER BY {order_sql} LIMIT ? OFFSET ?", [*params, limit, offset]
            )
        ]
        run = _last_run(conn)
    return {"total": total, "total_all": total_all, "items": items, "run": run}


@router.get("/facets")
def facets() -> dict[str, Any]:
    with open_db() as conn:
        refresh_saved(conn)

        def counts(expr: str) -> list[dict[str, Any]]:
            return [
                {"value": r[0], "n": r[1]}
                for r in conn.execute(
                    f"SELECT {expr}, count(*) FROM build_db b JOIN car c ON c.id = b.car_id "
                    f"WHERE {expr} IS NOT NULL GROUP BY {expr} ORDER BY {expr}"
                )
            ]

        return {
            "total": conn.execute("SELECT count(*) FROM build_db").fetchone()[0],
            "cars": conn.execute("SELECT count(DISTINCT car_id) FROM build_db").fetchone()[0],
            "classes": [
                dict(r) for r in conn.execute("SELECT code, max_pi, color FROM car_class ORDER BY sort")
            ],
            "class_counts": counts("b.class_code"),
            "drives": counts("b.drive"),
            "types": counts("c.type"),
            "makes": counts("c.make"),
            "countries": counts("c.country"),
            "tires": counts("b.tire_compound"),
            "pi_statuses": counts("b.pi_status"),
            "sources": counts("b.source"),
            "run": _last_run(conn),
        }


@router.post("/generate/{car_id}")
def generate_for_car(car_id: int) -> dict[str, Any]:
    """Run the recommender for one car (every class cap) and replace that car's rows. The whole catalogue is
    generated from the command line (`fh6 builds generate`), which can use several processes."""
    with open_db() as conn:
        if conn.execute("SELECT 1 FROM car WHERE id = ?", (car_id,)).fetchone() is None:
            raise HTTPException(404, f"Car {car_id} not found")
        return generate(conn, get_paths().database, Params(car_ids=[car_id]))
