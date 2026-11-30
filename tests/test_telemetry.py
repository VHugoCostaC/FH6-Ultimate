from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path
from typing import Any

import pytest
import test_upgrades
from fastapi.testclient import TestClient

from fh6.api.app import app
from fh6.cli import main
from fh6.config import get_paths
from fh6.pipeline.runs import run_import
from fh6.telemetry import rawfile
from fh6.telemetry.capture import STABLE_PACKETS, CaptureSession, Expected
from fh6.telemetry.packet import LISTED_SIZE, OFFSETS, PacketError, build, check_layout, parse
from fh6.telemetry.tools import inspect

# SYNTHETIC packets built from the documented layout. Not recorded from the game.
DRIVING: dict[str, Any] = {
    "IsRaceOn": 1, "EngineMaxRpm": 7000.0, "EngineIdleRpm": 800.0, "CurrentEngineRpm": 5000.0,
    "CarOrdinal": 9001, "CarClass": 0, "CarPerformanceIndex": 362, "DrivetrainType": 1, "NumCylinders": 4,
    "Power": 100000.0, "Torque": 250.0, "Fuel": 0.8, "Gear": 3, "Accel": 255,
}  # fmt: skip


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
    return port if not 5200 <= port <= 5300 else free_port()


def send(port: int, packets: list[bytes]) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for p in packets:
            s.sendto(p, ("127.0.0.1", port))
            time.sleep(0.0005)


def test_layout_matches_the_documented_offsets() -> None:
    assert LISTED_SIZE == 323
    assert (OFFSETS["CarOrdinal"], OFFSETS["CarPerformanceIndex"], OFFSETS["Power"], OFFSETS["Torque"]) == (
        212,
        220,
        260,
        264,
    )
    data = build(DRIVING)
    assert len(data) == 324
    p = parse(data)
    assert p["CarPerformanceIndex"] == 362 and p.class_code == "D" and p.drivetrain == "RWD"
    assert parse(data[:323])["CarOrdinal"] == 9001  # the 324th byte is not needed
    with pytest.raises(PacketError):
        parse(data[:300])
    assert all(c["ok"] for c in check_layout(p))
    bad = check_layout(parse(build({**DRIVING, "CarPerformanceIndex": 750})))  # class D with PI 750
    assert not next(c for c in bad if c["check"] == "class matches PI band")["ok"]


def test_capture_session_checks() -> None:
    s = CaptureSession(1, "a" * 40, Expected(9001, "RWD", 4), 0)
    s.feed(build({**DRIVING, "IsRaceOn": 0}))
    assert s.summary()["driving_packets"] == 0 and not s.summary()["can_save"]
    for _ in range(STABLE_PACKETS):
        s.feed(build(DRIVING))
    sm = s.summary()
    assert sm["can_save"] and sm["needs_confirmation"] == []
    assert sm["car"]["pi"] == 362 and sm["peaks"]["power_kw"] == 100 and sm["peaks"]["full_throttle_seen"]
    s2 = CaptureSession(1, "a" * 40, Expected(1234, "AWD", 8), 0)
    for _ in range(STABLE_PACKETS):
        s2.feed(build(DRIVING))
    assert set(s2.summary()["needs_confirmation"]) == {"car id", "drivetrain", "cylinders"}
    s2.feed(build({**DRIVING, "CarPerformanceIndex": 365}))  # a second PI: not stable
    assert not s2.summary()["can_save"]


@pytest.fixture
def client(data_dir: Path, tmp_path: Path) -> TestClient:
    raw = tmp_path / "doc.json"
    raw.write_text(json.dumps(test_upgrades.document()), encoding="utf-8")
    run_import(get_paths(), raw)
    return TestClient(app)


def _build(c: TestClient) -> tuple[int, int]:
    d = c.post("/api/calc", json={"car_id": 9001}).json()
    intake = next(s for s in d["slots"] if s["slot_type"] == "Intake")
    race = next(o["id"] for o in intake["options"] if o["name"] == "Race Intake")
    b = c.post("/api/builds", json={"car_id": 9001, "name": "t", "parts": {"Intake": race}}).json()
    return int(b["build"]["id"]), int(race)


def _wait(c: TestClient, n: int) -> dict[str, Any]:
    for _ in range(100):
        cur: dict[str, Any] = c.get("/api/captures/current").json()
        if cur.get("driving_packets", 0) >= n:
            return cur
        time.sleep(0.05)
    raise AssertionError(cur)


def test_capture_saves_measured_pi(client: TestClient) -> None:
    c = client
    bid, race = _build(c)
    port = free_port()
    r = c.post("/api/captures", json={"build_id": bid, "port": port})
    assert r.status_code == 200, r.text
    assert c.post("/api/captures", json={"build_id": bid, "port": free_port()}).status_code == 409
    send(port, [build(DRIVING)] * (STABLE_PACKETS + 10))
    cur = _wait(c, STABLE_PACKETS + 10)
    assert cur["can_save"] and cur["car"]["pi"] == 362
    stop = c.post("/api/captures/current/stop", json={"save": True, "record_peaks": True})
    assert stop.status_code == 200, stop.text
    assert c.get("/api/captures/current").json() == {"active": False}

    d = c.post("/api/calc", json={"car_id": 9001, "parts": {"Intake": race}}).json()
    assert d["pi"]["status"] == "MEASURED" and d["pi"]["pi"] == 362
    assert d["measured"]["pi"]["method"] == "telemetry"
    assert d["measured"]["power"]["value"] == 100 and d["measured"]["power"]["unit"] == "kW"
    cap = c.get("/api/captures", params={"build_id": bid}).json()["items"][0]
    raw = get_paths().data / cap["raw_path"]
    assert len(list(rawfile.read(raw))) == STABLE_PACKETS + 10
    assert inspect(raw)["identities"][0]["pi"] == 362


def test_capture_mismatch_needs_confirmation(client: TestClient) -> None:
    c = client
    bid, _ = _build(c)
    port = free_port()
    c.post("/api/captures", json={"build_id": bid, "port": port})
    send(port, [build({**DRIVING, "CarOrdinal": 4242})] * STABLE_PACKETS)
    _wait(c, STABLE_PACKETS)
    r = c.post("/api/captures/current/stop", json={"save": True})
    assert r.status_code == 409 and "car id" in r.text
    assert c.post("/api/captures/current/stop", json={"save": True, "confirm": ["car id"]}).status_code == 200


def test_capture_refuses_game_ports_and_cancel(client: TestClient) -> None:
    c = client
    bid, _ = _build(c)
    assert c.post("/api/captures", json={"build_id": bid, "port": 5250}).status_code == 400
    port = free_port()
    c.post("/api/captures", json={"build_id": bid, "port": port})
    assert c.post("/api/captures/current/stop", json={"save": True}).status_code == 409  # no packets
    assert c.post("/api/captures/current/stop", json={"save": False}).json()["saved"] is False
    assert c.get("/api/captures", params={"build_id": bid}).json()["items"] == []


def test_cli_record_and_inspect(data_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    port = free_port()
    out = tmp_path / "rec.bin"
    t = threading.Timer(0.5, send, args=(port, [build(DRIVING)] * 20))
    t.start()
    assert main(["telemetry", "record", "--port", str(port), "--seconds", "1.5", "--out", str(out)]) == 0
    t.join()
    text = capsys.readouterr().out
    assert "Recorded 20 packets" in text and "PI 362" in text and "FAIL" not in text
