"""Build calculator and saved builds. All figures come from fh6.engine; this module only moves data."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from fh6.api.cars import open_db
from fh6.engine import effects
from fh6.engine.fingerprint import fingerprint
from fh6.engine.model import CONVERSION_KINDS, BuildSpec, CarTree, Option
from fh6.engine.pi import build_pi
from fh6.engine.pi_estimate import model_for
from fh6.engine.repo import load_tree
from fh6.engine.resolve import Resolved, resolve

router = APIRouter(tags=["builds"])

Metric = Literal[
    "pi",
    "power",
    "torque",
    "weight",
    "front_pct",
    "top_speed",
    "r_speed",
    "r_handling",
    "r_accel",
    "r_launch",
    "r_braking",
    "r_offroad",
]
METRIC_UNITS: dict[str, set[str | None]] = {
    "pi": {None},
    "power": {"hp", "kW"},
    "torque": {"N·m", "lb-ft"},
    "weight": {"kg", "lb"},
    "front_pct": {"%"},
    "top_speed": {"km/h", "mph"},
    **{r: {None} for r in ("r_speed", "r_handling", "r_accel", "r_launch", "r_braking", "r_offroad")},
}


class SpecIn(BaseModel):
    car_id: int
    conversions: dict[str, int] = Field(default_factory=dict)
    parts: dict[str, int] = Field(default_factory=dict)


class BuildIn(SpecIn):
    name: str = Field(min_length=1, max_length=120)
    notes: str = Field(default="", max_length=4000)


class ObservationIn(BaseModel):
    metric: Metric
    value: float
    unit: str | None = None
    note: str = Field(default="", max_length=1000)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _tree(conn: sqlite3.Connection, car_id: int) -> CarTree:
    tree = load_tree(conn, car_id)
    if tree is None:
        raise HTTPException(404, f"Car {car_id} not found")
    return tree


def _classes(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    return [(r[0], r[1]) for r in conn.execute("SELECT code, max_pi FROM car_class")]


def _latest_observations(conn: sqlite3.Connection, sha: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in conn.execute(
        "SELECT id, build_id, metric, value, unit, method, observed_at, note FROM observation "
        "WHERE parts_sha1 = ? ORDER BY observed_at, id",
        (sha,),
    ):
        out[r["metric"]] = dict(r)  # later rows win: the latest observation per metric
    return out


def _option(o: Option) -> dict[str, Any]:
    return {
        "id": o.id,
        "name": o.name,
        "level": o.level,
        "is_stock": o.is_stock,
        "price_cr": o.price_cr,
        "mass_kg": o.mass_kg,
        "manufacturer": o.manufacturer,
        "attrs": o.attrs,
    }


def calculate(conn: sqlite3.Connection, spec: BuildSpec) -> dict[str, Any]:
    tree = _tree(conn, spec.car_id)
    r = resolve(tree, spec)
    sha = fingerprint(spec.car_id, r)
    measured = _latest_observations(conn, sha) if r.valid else {}
    car = tree.car
    out = effects.output(tree, r)
    mass_fig = effects.mass(tree, r)
    return {
        "car": {
            "id": car.car_id,
            "name": car.name,
            "pi": car.pi,
            "class_code": car.class_code,
            "mass_kg": car.mass_kg,
            "front_pct": car.front_pct,
            "power_kw": car.power_kw,
            "power_hp": car.power_hp,
            "torque_nm": car.torque_nm,
            "torque_lbft": car.torque_lbft,
        },
        "valid": r.valid,
        "problems": [asdict(p) for p in r.problems],
        "conversions": [
            {
                "kind": k,
                "chosen_id": r.conversions[k].id if k in r.conversions else None,
                "entries": [
                    {
                        "id": c.id,
                        "name": c.name,
                        "is_stock": c.is_stock,
                        "price_cr": c.price_cr,
                        "mass_kg": c.mass_kg,
                        "attrs": c.attrs,
                    }
                    for c in tree.conversions[k]
                ],
            }
            for k in CONVERSION_KINDS
            if tree.conversions.get(k)
        ],
        "slots": [
            {
                "area": s.area,
                "slot_type": s.slot_type,
                "origin": r.slot_origin.get(s.slot_type),
                "chosen_id": r.choices[s.slot_type].id if s.slot_type in r.choices else None,
                "options": [_option(o) for o in s.options],
            }
            for s in r.slots
        ],
        "figures": {
            "cost": asdict(effects.cost(r)),
            "mass": asdict(mass_fig),
            "torque_nm": asdict(out["torque_nm"]),
            "power_kw": asdict(out["power_kw"]),
        },
        "pi": asdict(build_pi(tree, r, measured.get("pi"), _classes(conn), model_for(conn), mass_fig.value))
        if r.valid
        else None,
        "fingerprint": sha,
        "measured": measured,
        "saved_builds": [
            dict(b)
            for b in conn.execute("SELECT id, name FROM build WHERE parts_sha1 = ? ORDER BY id", (sha,))
        ],
    }


@router.post("/api/calc")
def calc(spec: SpecIn) -> dict[str, Any]:
    with open_db() as conn:
        return calculate(conn, BuildSpec(spec.car_id, spec.conversions, spec.parts))


def _save(conn: sqlite3.Connection, body: BuildIn, build_id: int | None) -> int:
    tree = _tree(conn, body.car_id)
    r = resolve(tree, BuildSpec(body.car_id, body.conversions, body.parts))
    if not r.valid:
        raise HTTPException(
            422, {"message": "Build is not valid", "problems": [asdict(p) for p in r.problems]}
        )
    sha = fingerprint(body.car_id, r)
    now = _now()
    with conn:
        if build_id is None:
            cur = conn.execute(
                "INSERT INTO build(car_id, name, notes, parts_sha1, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                (body.car_id, body.name, body.notes, sha, now, now),
            )
            build_id = int(cur.lastrowid or 0)
        else:
            n = conn.execute(
                "UPDATE build SET car_id=?, name=?, notes=?, parts_sha1=?, updated_at=? WHERE id=?",
                (body.car_id, body.name, body.notes, sha, now, build_id),
            ).rowcount
            if n == 0:
                raise HTTPException(404, f"Build {build_id} not found")
            conn.execute("DELETE FROM build_conversion WHERE build_id=?", (build_id,))
            conn.execute("DELETE FROM build_part WHERE build_id=?", (build_id,))
        conn.executemany(
            "INSERT INTO build_conversion(build_id, kind, name) VALUES (?,?,?)",
            [(build_id, k, c.name) for k, c in r.conversions.items() if not c.is_stock],
        )
        conn.executemany(
            "INSERT INTO build_part(build_id, slot_type, option_name, source_option_id) VALUES (?,?,?,?)",
            [(build_id, t, o.name, o.source_option_id) for t, o in r.choices.items() if not o.is_stock],
        )
    return build_id


def _spec_from_saved(conn: sqlite3.Connection, build_id: int) -> tuple[dict[str, Any], BuildSpec, list[str]]:
    """Map a saved build (stored by names) onto the current catalogue. Returns what could not be matched."""
    b = conn.execute("SELECT * FROM build WHERE id=?", (build_id,)).fetchone()
    if b is None:
        raise HTTPException(404, f"Build {build_id} not found")
    tree = _tree(conn, b["car_id"])
    missing: list[str] = []
    conversions: dict[str, int] = {}
    for kind, name in conn.execute("SELECT kind, name FROM build_conversion WHERE build_id=?", (build_id,)):
        c = next((c for c in tree.conversions.get(kind, ()) if c.name == name), None)
        if c is None:
            missing.append(f"{kind} conversion '{name}'")
        else:
            conversions[kind] = c.id
    resolved: Resolved = resolve(tree, BuildSpec(b["car_id"], conversions, {}))
    slots = {s.slot_type: s for s in resolved.slots}
    parts: dict[str, int] = {}
    for slot_type, name in conn.execute(
        "SELECT slot_type, option_name FROM build_part WHERE build_id=?", (build_id,)
    ):
        o = (
            next((o for o in slots[slot_type].options if o.name == name), None)
            if slot_type in slots
            else None
        )
        if o is None:
            missing.append(f"{slot_type}: '{name}'")
        else:
            parts[slot_type] = o.id
    return dict(b), BuildSpec(b["car_id"], conversions, parts), missing


@router.post("/api/builds")
def create_build(body: BuildIn) -> dict[str, Any]:
    with open_db() as conn:
        build_id = _save(conn, body, None)
        return get_build_in(conn, build_id)


@router.put("/api/builds/{build_id}")
def update_build(build_id: int, body: BuildIn) -> dict[str, Any]:
    with open_db() as conn:
        _save(conn, body, build_id)
        return get_build_in(conn, build_id)


@router.delete("/api/builds/{build_id}")
def delete_build(build_id: int) -> dict[str, Any]:
    with open_db() as conn, conn:
        if conn.execute("DELETE FROM build WHERE id=?", (build_id,)).rowcount == 0:
            raise HTTPException(404, f"Build {build_id} not found")
    return {"deleted": build_id}


def get_build_in(conn: sqlite3.Connection, build_id: int) -> dict[str, Any]:
    b, spec, missing = _spec_from_saved(conn, build_id)
    observations = [
        {**dict(o), "current": o["parts_sha1"] == b["parts_sha1"]}
        for o in conn.execute(
            "SELECT * FROM observation WHERE build_id=? ORDER BY observed_at DESC, id DESC", (build_id,)
        )
    ]
    return {
        "build": b,
        "spec": {"car_id": spec.car_id, "conversions": spec.conversions, "parts": spec.parts},
        "missing": missing,
        "observations": observations,
    }


@router.get("/api/builds/{build_id}")
def get_build(build_id: int) -> dict[str, Any]:
    with open_db() as conn:
        return get_build_in(conn, build_id)


@router.get("/api/builds")
def list_builds(car_id: int | None = None) -> dict[str, Any]:
    where, params = ("WHERE b.car_id = ?", [car_id]) if car_id is not None else ("", [])
    with open_db() as conn:
        rows = conn.execute(
            "SELECT b.id, b.car_id, c.name AS car_name, b.name, b.updated_at, b.parts_sha1, "
            "(SELECT value FROM observation o WHERE o.parts_sha1 = b.parts_sha1 AND o.metric = 'pi' "
            " ORDER BY observed_at DESC, id DESC LIMIT 1) AS measured_pi "
            f"FROM build b LEFT JOIN car c ON c.id = b.car_id {where} ORDER BY b.updated_at DESC, b.id DESC",
            params,
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/api/builds/{build_id}/observations")
def add_observation(build_id: int, body: ObservationIn) -> dict[str, Any]:
    if body.unit not in METRIC_UNITS[body.metric]:
        raise HTTPException(
            400, f"unit for {body.metric} must be one of {sorted(map(str, METRIC_UNITS[body.metric]))}"
        )
    if body.metric == "pi" and not (100 <= body.value <= 999 and body.value == int(body.value)):
        raise HTTPException(400, "PI must be a whole number from 100 to 999")
    with open_db() as conn:
        b = conn.execute("SELECT parts_sha1 FROM build WHERE id=?", (build_id,)).fetchone()
        if b is None:
            raise HTTPException(404, f"Build {build_id} not found")
        with conn:
            conn.execute(
                "INSERT INTO observation(build_id, parts_sha1, metric, value, unit, method, observed_at, note) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (
                    build_id,
                    b["parts_sha1"],
                    body.metric,
                    body.value,
                    body.unit,
                    "ingame_screen",
                    _now(),
                    body.note,
                ),
            )
        return get_build_in(conn, build_id)


@router.delete("/api/observations/{obs_id}")
def delete_observation(obs_id: int) -> dict[str, Any]:
    with open_db() as conn, conn:
        if conn.execute("DELETE FROM observation WHERE id=?", (obs_id,)).rowcount == 0:
            raise HTTPException(404, f"Observation {obs_id} not found")
    return {"deleted": obs_id}
