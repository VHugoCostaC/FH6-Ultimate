"""Telemetry capture endpoints: start listening for a build, watch live, stop and save as MEASURED."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from fh6.api.builds import _spec_from_saved, _tree
from fh6.api.cars import open_db
from fh6.config import get_paths
from fh6.engine.fingerprint import fingerprint
from fh6.engine.resolve import resolve
from fh6.telemetry import rawfile
from fh6.telemetry.capture import CaptureSession, Expected
from fh6.telemetry.listener import DEFAULT_PORT, Listener

router = APIRouter(tags=["telemetry"])

_lock = threading.Lock()
_session: CaptureSession | None = None
_listener: Listener | None = None


class StartIn(BaseModel):
    build_id: int
    port: int = DEFAULT_PORT


class StopIn(BaseModel):
    save: bool = True
    confirm: list[str] = []  # names of 'confirm' checks the user accepts despite a mismatch
    record_peaks: bool = False  # the user did a full-throttle pull through the rev range


def _close() -> None:
    global _session, _listener
    if _listener is not None:
        _listener.close()
    _session, _listener = None, None


@router.post("/api/captures")
def start_capture(body: StartIn) -> dict[str, Any]:
    global _session, _listener
    with open_db() as conn:
        b, spec, missing = _spec_from_saved(conn, body.build_id)
        if missing:
            raise HTTPException(409, f"The build has parts that are not in the current data: {missing}")
        tree = _tree(conn, spec.car_id)
        r = resolve(tree, spec)
        sha = fingerprint(spec.car_id, r)
        if sha != b["parts_sha1"]:
            raise HTTPException(409, "The saved build no longer matches its parts; save it again first.")
        car = conn.execute("SELECT drive, cylinders FROM car WHERE id=?", (spec.car_id,)).fetchone()
    swapped_engine = any(k in r.conversions and not r.conversions[k].is_stock for k in ("engine", "motor"))
    swapped_drive = "drivetrain" in r.conversions and not r.conversions["drivetrain"].is_stock
    expected = Expected(
        car_id=spec.car_id,
        drive=None if swapped_drive else car["drive"],  # a swap's target drivetrain is not given as a field
        cylinders=None if swapped_engine else car["cylinders"],
    )
    with _lock:
        if _session is not None:
            raise HTTPException(409, "A capture is already running. Stop it first.")
        session = CaptureSession(body.build_id, sha, expected, body.port)
        try:
            _listener = Listener(body.port, session.feed)
        except (ValueError, OSError) as e:
            raise HTTPException(400, f"Cannot listen on 127.0.0.1:{body.port}: {e}") from e
        _session = session
    return {"active": True, **session.summary()}


@router.get("/api/captures/current")
def current_capture() -> dict[str, Any]:
    s = _session
    return {"active": False} if s is None else {"active": True, **s.summary()}


@router.post("/api/captures/current/stop")
def stop_capture(body: StopIn) -> dict[str, Any]:
    with _lock:
        s = _session
        if s is None:
            raise HTTPException(404, "No capture is running.")
        summary = s.summary()
        if not body.save:
            _close()
            return {"saved": False, "summary": summary}
        if not summary["can_save"]:
            raise HTTPException(409, {"message": "Not enough data to save", "checks": summary["checks"]})
        unconfirmed = [c for c in summary["needs_confirmation"] if c not in body.confirm]
        if unconfirmed:
            raise HTTPException(409, {"message": "Confirm these mismatches first", "checks": unconfirmed})
        if body.record_peaks and not summary["peaks"]["full_throttle_seen"]:
            raise HTTPException(409, "No full-throttle input was seen, so the peaks are not a full pull.")
        _close()
    capture_id = _store(s, summary, body)
    return {"saved": True, "capture_id": capture_id, "summary": summary}


def _store(s: CaptureSession, summary: dict[str, Any], body: StopIn) -> int:
    paths = get_paths()
    car = summary["car"]
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with open_db() as conn, conn:
        cur = conn.execute(
            "INSERT INTO telemetry_capture(build_id, parts_sha1, started_at, ended_at, port, packets, driving_packets, "
            "packet_sizes_json, car_ordinal, car_class_index, pi, drivetrain_type, num_cylinders, car_group, "
            "engine_max_rpm, peak_power_w, peak_power_rpm, peak_torque_nm, peak_torque_rpm, checks_json, confirmed_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                s.build_id, s.parts_sha1, s.started_at, now, s.port, s.packets, s.driving_packets,
                json.dumps(summary["sizes"]), car["car_ordinal"], car["class_index"], car["pi"],
                {"FWD": 0, "RWD": 1, "AWD": 2}.get(car["drivetrain"] or ""), car["num_cylinders"], car["car_group"],
                s.engine_max_rpm, s.peak_power_w, s.peak_power_rpm, s.peak_torque_nm, s.peak_torque_rpm,
                json.dumps(summary["checks"]), json.dumps(body.confirm),
            ),
        )  # fmt: skip
        capture_id = int(cur.lastrowid or 0)
        raw_rel = f"telemetry/capture_{capture_id:05d}.bin"
        rawfile.write(paths.data / raw_rel, s.raw)
        conn.execute("UPDATE telemetry_capture SET raw_path=? WHERE id=?", (raw_rel, capture_id))
        obs: list[tuple[str, float, str | None, str]] = [
            ("pi", float(car["pi"]), None, "PI sent by the game (Data Out)")
        ]
        if body.record_peaks and s.peak_power_w is not None and s.peak_torque_nm is not None:
            note = "peak over a full-throttle pull (Data Out); the upgrade screen may round differently"
            obs += [("power", s.peak_power_w / 1000, "kW", note), ("torque", s.peak_torque_nm, "N·m", note)]
        conn.executemany(
            "INSERT INTO observation(build_id, parts_sha1, metric, value, unit, method, observed_at, note, capture_id) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            [(s.build_id, s.parts_sha1, m, v, u, "telemetry", now, n, capture_id) for m, v, u, n in obs],
        )
    return capture_id


@router.get("/api/captures")
def list_captures(build_id: int | None = None) -> dict[str, Any]:
    where, params = ("WHERE build_id = ?", [build_id]) if build_id is not None else ("", [])
    with open_db() as conn:
        rows = conn.execute(f"SELECT * FROM telemetry_capture {where} ORDER BY id DESC", params).fetchall()
    return {"items": [dict(r) for r in rows]}
