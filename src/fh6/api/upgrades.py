"""Upgrade catalogue endpoints: one car's full upgrade tree, part search across cars, and the engine swap browser."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, HTTPException

from fh6.api.cars import open_db

router = APIRouter(tags=["upgrades"])

CONVERSION_ORDER = ["engine", "motor", "drivetrain", "aspiration", "body"]
_OPTION_COLS = "id, source_option_id, name, level, is_stock, price_cr, mass_kg, manufacturer"


def _attrs(conn: sqlite3.Connection, col: str, ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    out: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for i in range(0, len(ids), 500):
        chunk = ids[i : i + 500]
        for r in conn.execute(
            f"SELECT {col}, key, value_json, num_value, unit FROM upgrade_attr "
            f"WHERE {col} IN ({', '.join('?' * len(chunk))}) ORDER BY rowid",
            chunk,
        ):
            out[r[0]].append(
                {
                    "key": r["key"],
                    "value": json.loads(r["value_json"]),
                    "num_value": r["num_value"],
                    "unit": r["unit"],
                }
            )
    return out


def _option(r: sqlite3.Row, attrs: dict[int, list[dict[str, Any]]]) -> dict[str, Any]:
    d = dict(r)
    d["is_stock"] = bool(d["is_stock"])
    d["attrs"] = attrs.get(d["id"], [])
    for k in ("area", "slot_type", "part_key", "category", "conversion_id", "slot_seq", "seq", "car_id"):
        d.pop(k, None)
    return d


def _tree(rows: list[sqlite3.Row], attrs: dict[int, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Rows in source order -> [{area, slots: [{slot_type, part_key, category, options}]}], keeping that order."""
    areas: dict[str, dict[tuple[int, str], dict[str, Any]]] = {}
    for r in rows:
        slots = areas.setdefault(r["area"], {})
        key = (r["slot_seq"], r["slot_type"])
        slot = slots.setdefault(
            key,
            {
                "slot_type": r["slot_type"],
                "part_key": r["part_key"],
                "category": r["category"],
                "options": [],
            },
        )
        slot["options"].append(_option(r, attrs))
    return [{"area": a, "slots": list(s.values())} for a, s in areas.items()]


@router.get("/api/cars/{car_id}/upgrades")
def car_upgrades(car_id: int) -> dict[str, Any]:
    """Every slot and option the source lists for this car, base tree first, then each conversion with its sub-tree."""
    with open_db() as conn:
        if conn.execute("SELECT 1 FROM car WHERE id=?", (car_id,)).fetchone() is None:
            raise HTTPException(404, f"Car {car_id} not found")
        rows = conn.execute(
            f"SELECT {_OPTION_COLS}, area, slot_type, part_key, category, conversion_id, slot_seq, seq "
            "FROM upgrade_option WHERE car_id=? ORDER BY id",
            (car_id,),
        ).fetchall()
        convs = conn.execute(
            f"SELECT {_OPTION_COLS}, kind, seq FROM conversion WHERE car_id=? ORDER BY id", (car_id,)
        ).fetchall()
        opt_attrs = _attrs(conn, "option_id", [r["id"] for r in rows])
        conv_attrs = _attrs(conn, "conversion_id", [c["id"] for c in convs])

    by_conv: dict[int | None, list[sqlite3.Row]] = defaultdict(list)
    for r in rows:
        by_conv[r["conversion_id"]].append(r)
    kinds: dict[str, list[dict[str, Any]]] = {k: [] for k in CONVERSION_ORDER}
    for c in convs:
        entry = _option(c, conv_attrs)
        entry.pop("kind", None)
        entry["sub_tree"] = _tree(by_conv.get(c["id"], []), opt_attrs)
        kinds[c["kind"]].append(entry)
    base = by_conv.get(None, [])
    return {
        "car_id": car_id,
        "base": _tree(base, opt_attrs),
        "conversions": [{"kind": k, "entries": v} for k, v in kinds.items() if v],
        "counts": {
            "base_slots": len({(r["area"], r["slot_seq"]) for r in base}),
            "base_options": len(base),
            "conversion_entries": len(convs),
            "conversion_subtree_options": len(rows) - len(base),
        },
    }


@router.get("/api/parts/slots")
def part_slots() -> dict[str, Any]:
    """Every slot type in the catalogue, with how many cars have it and how many distinct option names it holds."""
    with open_db() as conn:
        rows = conn.execute(
            "SELECT slot_type, min(area) AS area, count(DISTINCT car_id) AS cars, count(DISTINCT name) AS names, "
            "count(*) AS options FROM upgrade_option GROUP BY slot_type ORDER BY area, slot_type"
        ).fetchall()
        totals = conn.execute(
            "SELECT count(*) AS options, sum(conversion_id IS NULL) AS base, count(DISTINCT car_id) AS cars "
            "FROM upgrade_option"
        ).fetchone()
        n_conv = conn.execute("SELECT count(*) FROM conversion").fetchone()[0]
    return {
        "slots": [dict(r) for r in rows],
        "totals": {
            "options": totals["options"],
            "base_options": totals["base"] or 0,
            "subtree_options": totals["options"] - (totals["base"] or 0),
            "conversion_entries": n_conv,
            "cars": totals["cars"],
        },
    }


@router.get("/api/parts/names")
def part_names(
    slot: str | None = None, q: str | None = None, area: str | None = None, limit: int = 300
) -> dict[str, Any]:
    """Distinct option names (optionally in one slot or area, filtered by words), with the number of cars offering each."""
    limit = max(1, min(limit, 1000))
    where, params = _part_where(slot, q, area)
    with open_db() as conn:
        total = conn.execute(
            f"SELECT count(*) FROM (SELECT 1 FROM upgrade_option {where} GROUP BY slot_type, name)", params
        ).fetchone()[0]
        rows = conn.execute(
            "SELECT slot_type, name, count(DISTINCT car_id) AS cars, sum(conversion_id IS NULL) AS in_base, "
            "sum(conversion_id IS NOT NULL) AS in_conversions, min(price_cr) AS price_min, max(price_cr) AS price_max "
            f"FROM upgrade_option {where} GROUP BY slot_type, name ORDER BY cars DESC, slot_type, name LIMIT ?",
            [*params, limit],
        ).fetchall()
    return {"total": total, "items": [dict(r) for r in rows]}


def _part_where(slot: str | None, q: str | None, area: str | None = None) -> tuple[str, list[object]]:
    where: list[str] = []
    params: list[object] = []
    if area:
        where.append("area = ?")
        params.append(area)
    if slot:
        where.append("slot_type = ?")
        params.append(slot)
    for word in (q or "").split():
        where.append("(name LIKE ? OR manufacturer LIKE ?)")
        params += [f"%{word}%", f"%{word}%"]
    return (f"WHERE {' AND '.join(where)}" if where else ""), params


@router.get("/api/parts/cars")
def part_cars(slot: str, name: str) -> dict[str, Any]:
    """Which cars offer this option in this slot, and where: in the base tree or only after a conversion."""
    with open_db() as conn:
        rows = conn.execute(
            "SELECT o.car_id, c.name AS car_name, c.class_code, c.pi, o.price_cr, o.mass_kg, o.is_stock, o.level, "
            "o.manufacturer, cv.kind AS conversion_kind, cv.name AS conversion_name "
            "FROM upgrade_option o JOIN car c ON c.id = o.car_id LEFT JOIN conversion cv ON cv.id = o.conversion_id "
            "WHERE o.slot_type = ? AND o.name = ? ORDER BY c.pi IS NULL, c.pi, c.id, o.id",
            (slot, name),
        ).fetchall()
    cars: dict[int, dict[str, Any]] = {}
    for r in rows:
        car = cars.setdefault(
            r["car_id"],
            {
                "id": r["car_id"],
                "name": r["car_name"],
                "class_code": r["class_code"],
                "pi": r["pi"],
                "offers": [],
            },
        )
        car["offers"].append(
            {
                "via": None
                if r["conversion_kind"] is None
                else {"kind": r["conversion_kind"], "name": r["conversion_name"]},
                "price_cr": r["price_cr"],
                "mass_kg": r["mass_kg"],
                "is_stock": bool(r["is_stock"]),
                "level": r["level"],
                "manufacturer": r["manufacturer"],
            }
        )
    return {"slot": slot, "name": name, "total": len(cars), "cars": list(cars.values())}


@router.get("/api/engine-swaps")
def engine_swaps(q: str | None = None) -> dict[str, Any]:
    """Engines offered as swaps, one row per engine name, with how many cars can take it and the figures' ranges."""
    where: list[str] = []
    params: list[object] = []
    for word in (q or "").split():
        where.append("(name LIKE ? OR game_name LIKE ? OR family LIKE ? OR from_car LIKE ?)")
        params += [f"%{word}%"] * 4
    w = f"WHERE {' AND '.join(where)}" if where else ""
    with open_db() as conn:
        rows = conn.execute(
            "SELECT name, game_name, min(family) AS family, min(layout) AS layout, min(cylinders) AS cylinders, "
            "min(aspiration) AS aspiration, min(displacement_l) AS displacement_l, min(diesel) AS diesel, "
            "min(from_car) AS from_car, min(from_car_id) AS from_car_id, count(DISTINCT car_id) AS cars, "
            "min(power_hp) AS hp_min, max(power_hp) AS hp_max, min(torque_nm) AS nm_min, max(torque_nm) AS nm_max, "
            "min(price_cr) AS price_min, max(price_cr) AS price_max "
            f"FROM car_engine_swap {w} GROUP BY name, game_name ORDER BY cars DESC, name",
            params,
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["diesel"] = None if d["diesel"] is None else bool(d["diesel"])
        items.append(d)
    return {"total": len(items), "items": items}


@router.get("/api/engine-swaps/cars")
def engine_swap_cars(name: str, game_name: str | None = None) -> dict[str, Any]:
    """Cars that can take this engine, with the swap's price and output as the source lists them for each car."""
    with open_db() as conn:
        rows = conn.execute(
            "SELECT s.car_id AS id, c.name, c.class_code, c.pi, c.engine AS stock_engine, s.power_hp, s.power_kw, "
            "s.torque_nm, s.torque_lbft, s.price_cr FROM car_engine_swap s JOIN car c ON c.id = s.car_id "
            "WHERE s.name = ? AND s.game_name IS ? ORDER BY c.pi IS NULL, c.pi, c.id",
            (name, game_name),
        ).fetchall()
    return {"name": name, "game_name": game_name, "total": len(rows), "cars": [dict(r) for r in rows]}
