from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
import synthetic
from fastapi.testclient import TestClient

from fh6.api.app import app
from fh6.catalog.fields import FIELDS
from fh6.config import get_paths
from fh6.db import MIGRATIONS, SCHEMA_VERSION, connect
from fh6.pipeline.runs import ImportRefused, run_import

SWAP = {
    "name": "Test V8",
    "gameName": "T V8",
    "family": "V8",
    "layout": "V",
    "cyl": 8,
    "asp": "NA",
    "dispL": 5.0,
    "diesel": False,
    "from": "2000 Testmake Donor",
    "fromId": 9999,
    "hp": 400,
    "kw": 298,
    "nm": 500,
    "lbft": 369,
    "price": 25000,
}


def _write(tmp_path: Path, doc: dict[str, Any]) -> Path:
    raw = tmp_path / "doc.json"
    raw.write_text(json.dumps(doc), encoding="utf-8")
    return raw


@pytest.fixture
def imported(data_dir: Path, tmp_path: Path) -> TestClient:
    doc = synthetic.document()
    doc["cars"][0]["swaps"] = [SWAP]
    doc["cars"][1]["flags"]["dlc"] = "Test Pack"
    doc["cars"][1]["t100"] = None
    run_import(get_paths(), _write(tmp_path, doc))
    return TestClient(app)


def test_import_loads_cars_exactly_as_found(imported: TestClient) -> None:
    conn = sqlite3.connect(get_paths().database)
    conn.row_factory = sqlite3.Row
    cars = {r["id"]: r for r in conn.execute("SELECT * FROM car")}
    assert set(cars) == {9001, 9002}
    raw = synthetic.document()["cars"][0]
    c = cars[9001]
    assert (c["pi"], c["class_code"], c["mass_kg"], c["power_hp"], c["torque_nm"]) == (
        raw["pi"],
        raw["cls"],
        raw["kg"],
        raw["hp"],
        raw["nm"],
    )
    assert cars[9002]["t0_100_s"] is None  # a missing value stays missing
    assert cars[9002]["dlc"] == "Test Pack"
    assert cars[9001]["dlc"] is None
    n_points = conn.execute("SELECT count(*) FROM car_torque_curve WHERE car_id=9001").fetchone()[0]
    assert n_points == len(raw["detail"]["curve"]["rpm"])
    assert [tuple(r) for r in conn.execute("SELECT drive FROM car_drive_swap WHERE car_id=9001")] == [
        ("AWD",)
    ]
    assert conn.execute("SELECT count(*) FROM car_class").fetchone()[0] == 8
    kinds = [r[0] for r in conn.execute("SELECT kind FROM import_run ORDER BY id")]
    assert kinds == ["validate", "import"]


def test_reimport_replaces_the_catalogue(imported: TestClient, tmp_path: Path) -> None:
    doc = synthetic.document()
    doc["cars"] = doc["cars"][:1]
    doc["meta"]["carCount"] = 1
    run_import(get_paths(), _write(tmp_path, doc))
    conn = sqlite3.connect(get_paths().database)
    assert [r[0] for r in conn.execute("SELECT id FROM car")] == [9001]
    assert conn.execute("SELECT count(*) FROM car_engine_swap").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM car_torque_curve WHERE car_id=9002").fetchone()[0] == 0


def test_failed_validation_imports_nothing(data_dir: Path, tmp_path: Path) -> None:
    doc = synthetic.document()
    doc["cars"][0]["pi"] = 1500  # out of range: an error
    with pytest.raises(ImportRefused):
        run_import(get_paths(), _write(tmp_path, doc))
    conn = sqlite3.connect(get_paths().database)
    assert conn.execute("SELECT count(*) FROM car").fetchone()[0] == 0
    assert [r[0] for r in conn.execute("SELECT kind FROM import_run")] == ["validate"]


def test_list_filters_and_sorting(imported: TestClient) -> None:
    c = imported
    all_cars = c.get("/api/cars").json()
    assert all_cars["total"] == 2
    assert [x["id"] for x in all_cars["items"]] == [9001, 9002]  # default: PI ascending
    assert all_cars["import"]["source_generated"] == "2000-01-01"
    assert [x["id"] for x in c.get("/api/cars", params={"sort": "pi", "order": "desc"}).json()["items"]] == [
        9002,
        9001,
    ]
    assert c.get("/api/cars", params={"cls": "A"}).json()["total"] == 1
    assert c.get("/api/cars", params={"cls": ["A", "D"]}).json()["total"] == 2
    assert c.get("/api/cars", params={"pi_min": 400}).json()["items"][0]["id"] == 9002
    assert c.get("/api/cars", params={"q": "model 9001"}).json()["total"] == 1
    # 9001 is RWD with an AWD swap; 9002 is AWD stock.
    assert c.get("/api/cars", params={"drive": "AWD"}).json()["total"] == 1
    assert c.get("/api/cars", params={"drive_any": "AWD"}).json()["total"] == 2
    assert c.get("/api/cars", params={"obtainable": True}).json()["total"] == 2
    assert c.get("/api/cars", params={"sort": "not_a_column"}).status_code == 400
    assert c.get("/api/cars", params={"order": "sideways"}).status_code == 400
    item = all_cars["items"][0]
    assert item["ev"] is False and item["autoshow"] is True


def test_nulls_sort_last_in_both_directions(imported: TestClient, tmp_path: Path) -> None:
    for order in ("asc", "desc"):
        ids = [
            x["id"]
            for x in imported.get("/api/cars", params={"sort": "t0_60_s", "order": order}).json()["items"]
        ]
        assert len(ids) == 2
    conn = sqlite3.connect(get_paths().database)
    conn.execute("UPDATE car SET top_kph = NULL WHERE id = 9001")
    conn.commit()
    for order in ("asc", "desc"):
        items = imported.get("/api/cars", params={"sort": "top_kph", "order": order}).json()["items"]
        assert items[-1]["id"] == 9001


def test_facets(imported: TestClient) -> None:
    f = imported.get("/api/cars/facets").json()
    assert f["cars"] == 2
    assert f["pi"] == [350, 650]
    assert [c["code"] for c in f["classes"]] == ["D", "C", "B", "A", "S1", "S2", "R", "X"]
    assert {d["value"]: d["n"] for d in f["drives"]} == {"AWD": 1, "RWD": 1}
    assert {d["value"]: d["n"] for d in f["drive_swaps"]} == {"AWD": 1, "RWD": 1}


def test_detail(imported: TestClient) -> None:
    d = imported.get("/api/cars/9001").json()
    assert d["car"]["name"] == "2000 Testmake Model 9001"
    assert d["class"]["code"] == "D"
    assert d["drive_swaps"] == ["AWD"]
    assert d["engine_swaps"][0]["name"] == "Test V8"
    assert d["engine_swaps"][0]["from_car_id"] == 9999
    assert d["engine_swaps"][0]["diesel"] is False
    raw_curve = synthetic.document()["cars"][0]["detail"]["curve"]
    assert d["curve"]["rpm"] == raw_curve["rpm"]
    assert d["curve"]["torque_nm"] == raw_curve["nm"]
    assert imported.get("/api/cars/1").status_code == 404


def test_fields_cover_every_stored_column(imported: TestClient) -> None:
    conn = sqlite3.connect(get_paths().database)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(car)")} - {
        "id",
        "import_run_id",
        "engine_from_id",
    }
    assert columns == {f.column for f in FIELDS}
    payload = imported.get("/api/cars/fields").json()
    assert {f["status"] for f in payload["fields"]} <= set(payload["statuses"])
    by_col = {f["column"]: f for f in payload["fields"]}
    assert by_col["pi"]["status"] == "game"
    assert by_col["brake_60_m"]["status"] == "source_estimate"


def test_cars_without_database(data_dir: Path) -> None:
    assert TestClient(app).get("/api/cars").status_code == 404


def test_migration_from_version_1_keeps_runs_and_issues(data_dir: Path) -> None:
    db = get_paths().database
    db.parent.mkdir(parents=True)
    old = sqlite3.connect(db)
    old.executescript(MIGRATIONS[0][1])
    old.execute("PRAGMA user_version = 1")
    old.execute("INSERT INTO source(key, name, url, terms_note) VALUES ('k', 'n', 'u', 't')")
    old.execute(
        "INSERT INTO import_run(source_id, kind, started_at, raw_path, file_sha256, file_bytes, parser_version, status) "
        "VALUES (1, 'validate', 'now', 'raw.json', ?, 1, 'v', 'ok')",
        ("a" * 64,),
    )
    old.execute(
        "INSERT INTO validation_issue(import_run_id, severity, code, path, message) VALUES (1, 'info', 'c', '$', 'm')"
    )
    old.commit()
    old.close()

    conn = connect(db)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert conn.execute("SELECT kind FROM import_run").fetchone()[0] == "validate"
    assert conn.execute("SELECT count(*) FROM validation_issue").fetchone()[0] == 1
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    # The rebuilt import_run accepts the new kind, and the issue still points at its run.
    conn.execute(
        "INSERT INTO import_run(source_id, kind, started_at, raw_path, file_sha256, file_bytes, parser_version, status) "
        "VALUES (1, 'import', 'now', 'raw.json', ?, 1, 'v', 'ok')",
        ("b" * 64,),
    )
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()
