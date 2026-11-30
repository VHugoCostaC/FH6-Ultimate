"""Load a validated milleni document into the vehicle tables.

The catalogue is a snapshot of one source file: an import replaces all car rows in one transaction, so the database never
mixes cars from two files. Values are copied as found; None stays NULL. Nothing is converted, rounded or filled in.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fh6.pipeline.schema.milleni import Car, CarClass

PARSER_VERSION = "milleni-load-v1"


def _b(v: bool | None) -> int | None:
    return None if v is None else int(v)


def _dlc(v: str | bool | None) -> str | None:
    if isinstance(v, bool):
        return "yes" if v else "no"
    return v


def car_row(car: Car, run_id: int) -> dict[str, Any]:
    e = car.engineInfo
    r = car.ratings
    t = car.tires
    f = car.flags
    return {
        "id": car.id,
        "import_run_id": run_id,
        "name": car.name,
        "year": car.year,
        "make": car.make,
        "model": car.model,
        "country": car.country,
        "region": car.region,
        "type": car.type,
        "type_group": car.typeGroup,
        "rarity": car.rarity,
        "unlock_source": car.source,
        "unlock_detail": car.sourceDetail,
        "class_code": car.cls,
        "pi": car.pi,
        "max_pi": car.maxPi,
        "max_class": car.maxCls,
        "price_cr": car.price,
        "added_update": car.added,
        "added_date": car.addedDate,
        "drive": car.drive,
        "placement": car.placement,
        "gears": car.gears,
        "ev": _b(car.ev),
        "engine": car.engine,
        "engine_game_name": e.gameName if e else None,
        "engine_family": e.family if e else None,
        "engine_layout": e.layout if e else None,
        "engine_diesel": _b(e.diesel) if e else None,
        "engine_from": e.from_ if e else None,
        "engine_from_id": e.fromId if e else None,
        "aspiration": car.aspiration,
        "cylinders": car.cylinders,
        "displacement_l": car.displacementL,
        "power_kw": car.kw,
        "power_hp": car.hp,
        "power_rpm": car.hpRpm,
        "torque_nm": car.nm,
        "torque_lbft": car.lbft,
        "torque_rpm": car.nmRpm,
        "redline_rpm": car.redline,
        "mass_kg": car.kg,
        "mass_lb": car.lb,
        "front_pct": car.frontPct,
        "kg_per_hp": car.pwrKgPerHp,
        "top_kph": car.topKph,
        "top_mph": car.topMph,
        "t0_60_s": car.t60,
        "t0_100_s": car.t100,
        "accel_source": car.accelSource,
        "qm_s": car.qmTime,
        "qm_mph": car.qmMph,
        "brake_60_m": car.b60m,
        "brake_60_ft": car.b60ft,
        "brake_100_m": car.b100m,
        "brake_100_ft": car.b100ft,
        "lat_g_60": car.lat60,
        "lat_g_120": car.lat120,
        "r_speed": r.speed if r else None,
        "r_handling": r.handling if r else None,
        "r_accel": r.accel if r else None,
        "r_launch": r.launch if r else None,
        "r_braking": r.braking if r else None,
        "r_offroad": r.offroad if r else None,
        "tire_front": t.front if t else None,
        "tire_rear": t.rear if t else None,
        "unobtainable": _b(f.unobtainable) if f else None,
        "autoshow": _b(f.autoshow) if f else None,
        "wheelspin": _b(f.wheelspin) if f else None,
        "dlc": _dlc(f.dlc) if f else None,
        "barn_find": _b(f.barnFind) if f else None,
        "treasure": _b(f.treasure) if f else None,
        "reward": _b(f.reward) if f else None,
    }


def _insert(conn: sqlite3.Connection, table: str, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    cols = list(rows[0])
    conn.executemany(
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        [tuple(r[c] for c in cols) for r in rows],
    )


def load_catalog(
    conn: sqlite3.Connection, run_id: int, classes: list[CarClass], cars: list[Car]
) -> dict[str, int]:
    """Replace the catalogue with these classes and cars. The caller owns the transaction."""
    conn.execute("DELETE FROM car")  # child rows go with ON DELETE CASCADE
    conn.execute("DELETE FROM car_class")
    _insert(
        conn,
        "car_class",
        [
            {
                "code": c.name,
                "sort": c.id,
                "max_pi": c.maxPi,
                "max_index": c.maxIndex,
                "color": c.color,
                "import_run_id": run_id,
            }
            for c in classes
        ],
    )
    _insert(conn, "car", [car_row(c, run_id) for c in cars])
    drive_swaps = [{"car_id": c.id, "drive": d} for c in cars for d in dict.fromkeys(c.driveSwaps)]
    _insert(conn, "car_drive_swap", drive_swaps)
    engine_swaps = [
        {
            "car_id": c.id,
            "seq": i,
            "name": s.name,
            "game_name": s.gameName,
            "family": s.family,
            "layout": s.layout,
            "cylinders": s.cyl,
            "aspiration": s.asp,
            "displacement_l": s.dispL,
            "diesel": _b(s.diesel),
            "from_car": s.from_,
            "from_car_id": s.fromId,
            "power_hp": s.hp,
            "power_kw": s.kw,
            "torque_nm": s.nm,
            "torque_lbft": s.lbft,
            "price_cr": s.price,
        }
        for c in cars
        for i, s in enumerate(c.swaps)
    ]
    _insert(conn, "car_engine_swap", engine_swaps)
    curve_points = [
        {"car_id": c.id, "idx": i, "rpm": rpm, "torque_nm": nm, "power_kw": kw}
        for c in cars
        if c.detail and c.detail.curve
        for i, (rpm, nm, kw) in enumerate(
            zip(
                c.detail.curve.rpm, c.detail.curve.nm, c.detail.curve.kw, strict=True
            )  # equal lengths: a mismatch fails validation
        )
    ]
    _insert(conn, "car_torque_curve", curve_points)
    return {
        "classes": len(classes),
        "cars": len(cars),
        "drive_swaps": len(drive_swaps),
        "engine_swaps": len(engine_swaps),
        "curve_points": len(curve_points),
    }
