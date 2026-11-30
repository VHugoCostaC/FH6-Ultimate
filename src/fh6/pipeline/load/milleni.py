"""Load a validated milleni document into the vehicle tables.

The catalogue is a snapshot of one source file: an import replaces all car rows in one transaction, so the database never
mixes cars from two files. Values are copied as found; None stays NULL. Nothing is converted, rounded or filled in.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from fh6.pipeline.schema.milleni import AttrValue, Car, CarClass, Option, PartType
from fh6.pipeline.validate.milleni import parse_percent

PARSER_VERSION = "milleni-load-v2"

CONVERSION_LISTS = {
    "engine": "engineOptions",
    "motor": "motorOptions",
    "drivetrain": "drivetrainOptions",
    "aspiration": "aspirationOptions",
    "body": "bodyOptions",
}
_UNIT_IN_KEY = re.compile(r"\(([^)]+)\)\s*$")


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


def attr_row(key: str, v: AttrValue) -> dict[str, Any]:
    """One attribute: the exact source value plus a number only when it is unambiguous."""
    num: float | None = None
    unit: str | None = None
    if isinstance(v, int | float) and not isinstance(v, bool):
        num = float(v)
        m = _UNIT_IN_KEY.search(key)
        unit = m.group(1) if m else None
    else:
        pct = parse_percent(v)
        if pct is not None:
            num, unit = pct, "%"
    return {"key": key, "value_json": json.dumps(v, ensure_ascii=False), "num_value": num, "unit": unit}


class _Upgrades:
    """Collects upgrade rows with explicit ids, so attributes can point at their option before insertion."""

    def __init__(self) -> None:
        self.conversions: list[dict[str, Any]] = []
        self.options: list[dict[str, Any]] = []
        self.attrs: list[dict[str, Any]] = []

    def _option_fields(self, o: Option) -> dict[str, Any]:
        return {
            "source_option_id": o.id,
            "name": o.name,
            "level": o.level,
            "is_stock": int(o.stock),
            "price_cr": o.price,
            "mass_kg": o.massKg,
            "manufacturer": o.mfr,
        }

    def slot(self, car_id: int, conv_id: int | None, area: str, slot_seq: int, t: PartType) -> None:
        for i, o in enumerate(t.options):
            oid = len(self.options) + 1
            self.options.append(
                {
                    "id": oid,
                    "car_id": car_id,
                    "conversion_id": conv_id,
                    "area": area,
                    "slot_type": t.type,
                    "part_key": t.part,
                    "category": t.category,
                    "slot_seq": slot_seq,
                    "seq": i,
                    **self._option_fields(o),
                }
            )
            self.attrs += [
                {"option_id": oid, "conversion_id": None, **attr_row(k, v)} for k, v in o.attrs.items()
            ]

    def car(self, car: Car) -> None:
        if car.detail is None:
            return
        for area in car.detail.upgrades:
            for si, t in enumerate(area.types):
                self.slot(car.id, None, area.area, si, t)
        for kind, list_name in CONVERSION_LISTS.items():
            for ci, conv in enumerate(getattr(car.detail, list_name)):
                cid = len(self.conversions) + 1
                self.conversions.append(
                    {"id": cid, "car_id": car.id, "kind": kind, "seq": ci, **self._option_fields(conv)}
                )
                self.attrs += [
                    {"option_id": None, "conversion_id": cid, **attr_row(k, v)} for k, v in conv.attrs.items()
                ]
                for si, sub in enumerate(conv.parts):
                    self.slot(car.id, cid, sub.area, si, sub)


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
    up = _Upgrades()
    for c in cars:
        up.car(c)
    _insert(conn, "conversion", up.conversions)
    _insert(conn, "upgrade_option", up.options)
    _insert(conn, "upgrade_attr", up.attrs)
    base_options = sum(1 for o in up.options if o["conversion_id"] is None)
    return {
        "upgrade_options": base_options,
        "conversion_entries": len(up.conversions),
        "conversion_subtree_options": len(up.options) - base_options,
        "upgrade_attrs": len(up.attrs),
        "classes": len(classes),
        "cars": len(cars),
        "drive_swaps": len(drive_swaps),
        "engine_swaps": len(engine_swaps),
        "curve_points": len(curve_points),
    }
