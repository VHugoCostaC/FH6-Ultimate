"""Loads a car's upgrade tree from the database into the engine model."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from typing import Any

from fh6.engine.model import CarTree, Conversion, Option, Slot, StockCar


def _attrs(conn: sqlite3.Connection, col: str, car_id: int) -> dict[int, dict[str, Any]]:
    table = "upgrade_option" if col == "option_id" else "conversion"
    out: dict[int, dict[str, Any]] = defaultdict(dict)
    for owner, key, value_json in conn.execute(
        f"SELECT a.{col}, a.key, a.value_json FROM upgrade_attr a JOIN {table} t ON t.id = a.{col} "
        "WHERE t.car_id = ? ORDER BY a.rowid",
        (car_id,),
    ):
        out[owner][key] = json.loads(value_json)
    return out


def load_tree(conn: sqlite3.Connection, car_id: int) -> CarTree | None:
    conn.row_factory = sqlite3.Row
    c = conn.execute("SELECT * FROM car WHERE id = ?", (car_id,)).fetchone()
    if c is None:
        return None
    curve = conn.execute(
        "SELECT rpm, torque_nm, power_kw FROM car_torque_curve WHERE car_id=? ORDER BY idx", (car_id,)
    ).fetchall()
    stock = StockCar(
        car_id=car_id,
        name=c["name"],
        pi=c["pi"],
        class_code=c["class_code"],
        mass_kg=c["mass_kg"],
        front_pct=c["front_pct"],
        power_kw=c["power_kw"],
        power_hp=c["power_hp"],
        torque_nm=c["torque_nm"],
        torque_lbft=c["torque_lbft"],
        power_rpm=c["power_rpm"],
        torque_rpm=c["torque_rpm"],
        curve_rpm=tuple(p["rpm"] for p in curve),
        curve_nm=tuple(p["torque_nm"] for p in curve),
        curve_kw=tuple(p["power_kw"] for p in curve),
    )
    oattrs = _attrs(conn, "option_id", car_id)
    cattrs = _attrs(conn, "conversion_id", car_id)

    slots: dict[int | None, dict[tuple[str, int, str], list[sqlite3.Row]]] = defaultdict(dict)
    for r in conn.execute("SELECT * FROM upgrade_option WHERE car_id = ? ORDER BY id", (car_id,)):
        slots[r["conversion_id"]].setdefault((r["area"], r["slot_seq"], r["slot_type"]), []).append(r)

    def build_slots(conv_id: int | None) -> tuple[Slot, ...]:
        out = []
        for (area, _, slot_type), rows in slots.get(conv_id, {}).items():
            out.append(
                Slot(
                    area=area,
                    slot_type=slot_type,
                    part_key=rows[0]["part_key"],
                    category=rows[0]["category"],
                    options=tuple(
                        Option(
                            id=r["id"],
                            source_option_id=r["source_option_id"],
                            name=r["name"],
                            level=r["level"],
                            is_stock=bool(r["is_stock"]),
                            price_cr=r["price_cr"],
                            mass_kg=r["mass_kg"],
                            manufacturer=r["manufacturer"],
                            attrs=oattrs.get(r["id"], {}),
                        )
                        for r in rows
                    ),
                )
            )
        return tuple(out)

    convs: dict[str, list[Conversion]] = defaultdict(list)
    for r in conn.execute("SELECT * FROM conversion WHERE car_id = ? ORDER BY id", (car_id,)):
        convs[r["kind"]].append(
            Conversion(
                id=r["id"],
                kind=r["kind"],
                name=r["name"],
                is_stock=bool(r["is_stock"]),
                price_cr=r["price_cr"],
                mass_kg=r["mass_kg"],
                attrs=cattrs.get(r["id"], {}),
                sub_tree=build_slots(r["id"]),
            )
        )
    return CarTree(stock, build_slots(None), {k: tuple(v) for k, v in convs.items()})
