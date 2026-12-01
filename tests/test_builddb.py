"""Build database: generation over every car and class cap, saved-build mirroring, list/filter/sort API."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
import test_upgrades
from fastapi.testclient import TestClient

from fh6.api.app import app
from fh6.builddb.generate import Params, _swap_drive, generate
from fh6.config import get_paths
from fh6.db import connect
from fh6.pipeline.runs import run_import


@pytest.fixture
def c(data_dir: Path, tmp_path: Path) -> TestClient:
    raw = tmp_path / "doc.json"
    raw.write_text(json.dumps(test_upgrades.document()), encoding="utf-8")
    run_import(get_paths(), raw)
    return TestClient(app)


def _generate(**kw: object) -> dict[str, object]:
    path = get_paths().database
    with connect(path) as conn:
        return generate(conn, path, Params(**kw))  # type: ignore[arg-type]


def test_empty_database_lists_nothing(c: TestClient) -> None:
    r = c.get("/api/build-db").json()
    assert r["total"] == 0 and r["total_all"] == 0 and r["run"] is None


def test_generate_stores_distinct_builds_with_provenance(c: TestClient) -> None:
    s = _generate(top_k=2)
    assert s["cars"] == 2 and s["rows"] > 0 and s["not_run"] == 0
    conn = sqlite3.connect(get_paths().database)
    rows = conn.execute("SELECT car_id, fingerprint, run_id, source, pi_status FROM build_db").fetchall()
    # One row per distinct build of a car, whatever class cap or torque-gain rule found it.
    assert len(rows) == len({(r[0], r[1]) for r in rows})
    assert {r[2] for r in rows} == {s["run_id"]} and {r[3] for r in rows} == {"recommender"}
    run = conn.execute("SELECT optimizer_version, finished_at, rows FROM build_db_run").fetchone()
    assert run[0].startswith("optimizer-") and run[1] and run[2] == s["rows"]

    # A second run replaces the recommender rows instead of piling up.
    s2 = _generate(top_k=2)
    assert conn.execute("SELECT count(*) FROM build_db").fetchone()[0] == s2["rows"]
    # Worker processes give the same builds as a single process.
    before = sorted(conn.execute("SELECT car_id, fingerprint FROM build_db").fetchall())
    _generate(top_k=2, jobs=2)
    assert sorted(conn.execute("SELECT car_id, fingerprint FROM build_db").fetchall()) == before


def test_list_filters_sorts_and_pages(c: TestClient) -> None:
    _generate(top_k=3)
    all_ = c.get("/api/build-db", params={"limit": 500}).json()
    assert all_["total"] == all_["total_all"] == len(all_["items"])
    row = all_["items"][0]
    for key in (
        "car_name",
        "make",
        "type",
        "spec",
        "changes",
        "upgrade_count",
        "cost_cr",
        "mass_kg",
        "pi_status",
    ):
        assert key in row
    assert row["upgrade_count"] == len(row["changes"])
    # Not modelled for a modified build: never stored, so never shown as a value.
    for key in ("r_speed", "t0_60_s", "lat_g_60", "front_pct"):
        assert key not in row

    one = c.get("/api/build-db", params={"car_id": 9001, "limit": 500}).json()
    assert one["total"] > 0 and {b["car_id"] for b in one["items"]} == {9001}

    costs = [
        b["cost_cr"]
        for b in c.get("/api/build-db", params={"sort": "cost", "order": "asc", "limit": 500}).json()["items"]
    ]
    known = [x for x in costs if x is not None]
    assert known == sorted(known) and costs[: len(known)] == known  # unknowns last

    page2 = c.get("/api/build-db", params={"sort": "cost", "order": "asc", "limit": 1, "offset": 1}).json()
    assert page2["items"][0]["cost_cr"] == costs[1]
    assert c.get("/api/build-db", params={"sort": "nope"}).status_code == 400
    assert c.get("/api/build-db", params={"drive": "NOPE"}).json()["total"] == 0

    f = c.get("/api/build-db/facets").json()
    assert f["total"] == all_["total"] and f["cars"] == 2
    assert sum(d["n"] for d in f["drives"]) == f["total"]


def test_saved_builds_appear_and_follow_changes(c: TestClient) -> None:
    calc = c.post("/api/calc", json={"car_id": 9001}).json()
    intake = next(s for s in calc["slots"] if s["slot_type"] == "Intake")
    race = next(o["id"] for o in intake["options"] if o["name"] == "Race Intake")
    bid = c.post("/api/builds", json={"car_id": 9001, "name": "Mine", "parts": {"Intake": race}}).json()[
        "build"
    ]["id"]
    saved = c.get("/api/build-db", params={"source": "saved"}).json()["items"]
    assert [(b["build_id"], b["name"], b["upgrade_count"]) for b in saved] == [(bid, "Mine", 1)]
    c.delete(f"/api/builds/{bid}")
    assert c.get("/api/build-db", params={"source": "saved"}).json()["total"] == 0


def test_generate_one_car_from_the_api(c: TestClient) -> None:
    r = c.post("/api/build-db/generate/9002").json()
    assert r["cars"] == 1 and r["rows"] > 0
    assert {b["car_id"] for b in c.get("/api/build-db", params={"limit": 500}).json()["items"]} == {9002}
    assert c.post("/api/build-db/generate/1").status_code == 404


def test_swap_drive_is_read_from_the_name_only() -> None:
    assert _swap_drive("AWD Swap", "RWD") == "AWD"
    assert _swap_drive("Conversion kit", "RWD") == "RWD"
    assert _swap_drive("FWD to RWD", None) is None  # ambiguous: do not guess
