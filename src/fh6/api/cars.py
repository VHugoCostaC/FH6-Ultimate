"""Vehicle catalogue endpoints: list with filters and sorting, facets for the filter controls, and car detail."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from fh6.catalog.fields import BOOL_COLUMNS, fields_payload
from fh6.config import get_paths
from fh6.db import connect

router = APIRouter(prefix="/api/cars", tags=["cars"])

LIST_COLUMNS = [
    "id",
    "name",
    "year",
    "make",
    "model",
    "country",
    "type",
    "rarity",
    "unlock_source",
    "class_code",
    "pi",
    "max_pi",
    "max_class",
    "drive",
    "placement",
    "engine",
    "aspiration",
    "ev",
    "power_hp",
    "power_kw",
    "torque_nm",
    "torque_lbft",
    "mass_kg",
    "mass_lb",
    "front_pct",
    "top_kph",
    "top_mph",
    "t0_60_s",
    "price_cr",
    "r_speed",
    "r_handling",
    "r_accel",
    "r_launch",
    "r_braking",
    "r_offroad",
    "unobtainable",
    "autoshow",
]
SORTABLE = set(LIST_COLUMNS)
Multi = Annotated[list[str] | None, Query()]


@contextmanager
def open_db() -> Iterator[sqlite3.Connection]:
    paths = get_paths()
    if not paths.database.exists():
        raise HTTPException(404, "No database yet. Run `fh6 data fetch`.")
    conn = connect(paths.database)
    try:
        yield conn
    finally:
        conn.close()


def _row(r: sqlite3.Row) -> dict[str, Any]:
    d = dict(r)
    for k in BOOL_COLUMNS & d.keys():
        if d[k] is not None:
            d[k] = bool(d[k])
    return d


def _in(col: str, values: list[str] | None, where: list[str], params: list[object]) -> None:
    if values:
        where.append(f"{col} IN ({', '.join('?' * len(values))})")
        params.extend(values)


def _catalog_import(conn: sqlite3.Connection) -> dict[str, Any] | None:
    r = conn.execute(
        "SELECT r.id, r.finished_at, r.source_generated, r.file_sha256, r.raw_path, s.name AS source_name, s.url "
        "FROM import_run r JOIN source s ON s.id = r.source_id "
        "WHERE r.id = (SELECT import_run_id FROM car LIMIT 1)"
    ).fetchone()
    return dict(r) if r else None


@router.get("")
def list_cars(
    q: str | None = None,
    make: Multi = None,
    cls: Multi = None,
    type: Multi = None,
    drive: Multi = None,
    drive_any: Multi = None,
    rarity: Multi = None,
    unlock: Multi = None,
    placement: Multi = None,
    country: Multi = None,
    ev: bool | None = None,
    obtainable: bool | None = None,
    pi_min: int | None = None,
    pi_max: int | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    sort: str = "pi",
    order: str = "asc",
    limit: int = 1000,
    offset: int = 0,
) -> dict[str, Any]:
    """Filter the catalogue. `drive` matches the stock drivetrain; `drive_any` also matches drivetrain swaps."""
    if sort not in SORTABLE:
        raise HTTPException(400, f"sort must be one of {sorted(SORTABLE)}")
    if order not in ("asc", "desc"):
        raise HTTPException(400, "order must be asc or desc")
    limit = max(1, min(limit, 1000))
    where: list[str] = []
    params: list[object] = []
    if q:
        for word in q.split():
            where.append("(name LIKE ? OR make LIKE ? OR model LIKE ? OR engine LIKE ?)")
            params.extend([f"%{word}%"] * 4)
    _in("make", make, where, params)
    _in("class_code", cls, where, params)
    _in("type", type, where, params)
    _in("drive", drive, where, params)
    _in("rarity", rarity, where, params)
    _in("unlock_source", unlock, where, params)
    _in("placement", placement, where, params)
    _in("country", country, where, params)
    if drive_any:
        marks = ", ".join("?" * len(drive_any))
        where.append(
            f"(drive IN ({marks}) OR id IN (SELECT car_id FROM car_drive_swap WHERE drive IN ({marks})))"
        )
        params.extend([*drive_any, *drive_any])
    if ev is not None:
        where.append("ev = ?")
        params.append(int(ev))
    if obtainable is not None:
        # unobtainable is NULL when the source does not say; such cars match neither filter value.
        where.append("unobtainable = ?")
        params.append(int(not obtainable))
    for col, op, val in (
        ("pi", ">=", pi_min),
        ("pi", "<=", pi_max),
        ("year", ">=", year_min),
        ("year", "<=", year_max),
    ):
        if val is not None:
            where.append(f"{col} {op} ?")
            params.append(val)
    w = f"WHERE {' AND '.join(where)}" if where else ""
    # NULLs always sort last, whatever the direction, so unknown values never look like extremes.
    order_sql = f"{sort} IS NULL, {sort} {order.upper()}, id"
    with open_db() as conn:
        total = conn.execute(f"SELECT count(*) FROM car {w}", params).fetchone()[0]
        items = [
            _row(r)
            for r in conn.execute(
                f"SELECT {', '.join(LIST_COLUMNS)} FROM car {w} ORDER BY {order_sql} LIMIT ? OFFSET ?",
                [*params, limit, offset],
            )
        ]
        imp = _catalog_import(conn)
    return {"total": total, "items": items, "import": imp}


@router.get("/facets")
def facets() -> dict[str, Any]:
    """Distinct values with counts for the filter controls, from the cars actually in the database."""
    with open_db() as conn:

        def counts(col: str, table: str = "car") -> list[dict[str, Any]]:
            return [
                {"value": r[0], "n": r[1]}
                for r in conn.execute(
                    f"SELECT {col}, count(*) FROM {table} WHERE {col} IS NOT NULL GROUP BY {col} ORDER BY {col}"
                )
            ]

        classes = [dict(r) for r in conn.execute("SELECT code, max_pi, color FROM car_class ORDER BY sort")]
        rng = conn.execute(
            "SELECT count(*) AS cars, min(pi) AS pi_min, max(pi) AS pi_max, min(year) AS year_min, "
            "max(year) AS year_max FROM car"
        ).fetchone()
        return {
            "cars": rng["cars"],
            "pi": [rng["pi_min"], rng["pi_max"]],
            "year": [rng["year_min"], rng["year_max"]],
            "classes": classes,
            "class_counts": counts("class_code"),
            "makes": counts("make"),
            "types": counts("type"),
            "drives": counts("drive"),
            "drive_swaps": counts("drive", "car_drive_swap"),
            "rarities": counts("rarity"),
            "unlock_sources": counts("unlock_source"),
            "placements": counts("placement"),
            "countries": counts("country"),
            "import": _catalog_import(conn),
        }


@router.get("/fields")
def fields() -> dict[str, Any]:
    """Label, unit and provenance status of every vehicle field."""
    return fields_payload()


@router.get("/{car_id}")
def car_detail(car_id: int) -> dict[str, Any]:
    with open_db() as conn:
        r = conn.execute("SELECT * FROM car WHERE id = ?", (car_id,)).fetchone()
        if r is None:
            raise HTTPException(404, f"Car {car_id} not found")
        car = _row(r)
        drive_swaps = [
            x[0]
            for x in conn.execute("SELECT drive FROM car_drive_swap WHERE car_id=? ORDER BY drive", (car_id,))
        ]
        engine_swaps = [
            _row(x)
            for x in conn.execute(
                "SELECT seq, name, game_name, family, layout, cylinders, aspiration, displacement_l, diesel, "
                "from_car, from_car_id, power_hp, power_kw, torque_nm, torque_lbft, price_cr "
                "FROM car_engine_swap WHERE car_id=? ORDER BY seq",
                (car_id,),
            )
        ]
        pts = conn.execute(
            "SELECT rpm, torque_nm, power_kw FROM car_torque_curve WHERE car_id=? ORDER BY idx", (car_id,)
        ).fetchall()
        cls = conn.execute(
            "SELECT code, max_pi, color FROM car_class WHERE code = ?", (car["class_code"],)
        ).fetchone()
        imp = _catalog_import(conn)
    return {
        "car": car,
        "class": dict(cls) if cls else None,
        "drive_swaps": drive_swaps,
        "engine_swaps": engine_swaps,
        "curve": (
            {
                "rpm": [p["rpm"] for p in pts],
                "torque_nm": [p["torque_nm"] for p in pts],
                "power_kw": [p["power_kw"] for p in pts],
            }
            if pts
            else None
        ),
        "import": imp,
    }
