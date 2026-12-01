from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
import synthetic
from fastapi.testclient import TestClient

from fh6.api.app import app
from fh6.config import get_paths
from fh6.pipeline.load.milleni import attr_row
from fh6.pipeline.runs import run_import
from fh6.pipeline.validate.milleni import validate_document

TWIN = {
    "id": 77,
    "name": "Twin Turbo",
    "level": 2,
    "stock": False,
    "price": 9000,
    "massKg": 25.0,
    "mfr": None,
    "attrs": {"Aspiration": "Twin Turbo"},
    "parts": [
        {
            "area": "Engine",
            "type": "Twin Turbo",
            "part": "TwinTurbo",
            "category": "Engine",
            "options": [
                {
                    "id": 1,
                    "name": "Street Twin Turbo",
                    "level": 1,
                    "stock": False,
                    "price": 4000,
                    "massKg": 5.0,
                    "mfr": None,
                    "attrs": {"Max boost (bar)": 0.8, "Torque gain": "+20.0%"},
                },
                {
                    "id": 2,
                    "name": "Race Twin Turbo",
                    "level": 3,
                    "stock": False,
                    "price": 9000,
                    "massKg": 8.0,
                    "mfr": "Testco",
                    "attrs": {"Max boost (bar)": 1.5},
                },
            ],
        },
        {
            "area": "Engine",
            "type": "Intake",
            "part": "Intake",
            "category": "Engine",
            "options": [
                {
                    "id": 3,
                    "name": "Race Intake",
                    "level": 3,
                    "stock": False,
                    "price": 1500,
                    "massKg": -2.0,
                    "mfr": None,
                    "attrs": {},
                },
            ],
        },
    ],
}


def document() -> dict[str, Any]:
    doc = synthetic.document()
    doc["cars"][0]["detail"]["aspirationOptions"].append(copy.deepcopy(TWIN))
    doc["cars"][0]["swaps"] = [
        {
            "name": "Test V8",
            "gameName": "T V8",
            "family": "V8",
            "layout": "V",
            "cyl": 8,
            "asp": "NA",
            "dispL": 5.0,
            "diesel": False,
            "from": "2000 Testmake Model 9002",
            "fromId": 9002,
            "hp": 400,
            "kw": 298,
            "nm": 500,
            "lbft": 369,
            "price": 25000,
        },
    ]
    return doc


@pytest.fixture
def client(data_dir: Path, tmp_path: Path) -> TestClient:
    raw = tmp_path / "doc.json"
    raw.write_text(json.dumps(document()), encoding="utf-8")
    run_import(get_paths(), raw)
    return TestClient(app)


def test_every_option_in_the_file_is_imported(client: TestClient) -> None:
    stats = validate_document(document()).stats
    conn = sqlite3.connect(get_paths().database)
    base = conn.execute("SELECT count(*) FROM upgrade_option WHERE conversion_id IS NULL").fetchone()[0]
    sub = conn.execute("SELECT count(*) FROM upgrade_option WHERE conversion_id IS NOT NULL").fetchone()[0]
    convs = conn.execute("SELECT count(*) FROM conversion").fetchone()[0]
    assert (base, convs, sub) == (
        stats["upgrade_options"],
        stats["conversion_entries"],
        stats["conversion_subtree_options"],
    )
    totals = client.get("/api/parts/slots").json()["totals"]
    assert totals["base_options"] == base and totals["subtree_options"] == sub


def test_attributes_keep_the_source_value() -> None:
    assert attr_row("Torque gain", "+3.9%") == {
        "key": "Torque gain",
        "value_json": '"+3.9%"',
        "num_value": 3.9,
        "unit": "%",
    }
    assert attr_row("Total mass (kg)", 1200) == {
        "key": "Total mass (kg)",
        "value_json": "1200",
        "num_value": 1200.0,
        "unit": "kg",
    }
    assert attr_row("Compound", "Sport")["num_value"] is None
    assert attr_row("Flag", True)["num_value"] is None  # a boolean is not a number


def test_car_upgrade_tree(client: TestClient) -> None:
    d = client.get("/api/cars/9001/upgrades").json()
    assert [a["area"] for a in d["base"]] == ["Engine", "Platform and Handling"]
    intake = d["base"][0]["slots"][0]
    assert intake["slot_type"] == "Intake"
    assert [o["name"] for o in intake["options"]] == ["Stock Intake", "Sport Intake", "Race Intake"]
    assert intake["options"][0]["is_stock"] is True
    assert intake["options"][1]["attrs"] == [
        {"key": "Torque gain", "value": "+2.0%", "num_value": 2.0, "unit": "%"}
    ]
    kinds = {c["kind"]: c["entries"] for c in d["conversions"]}
    assert set(kinds) == {"engine", "aspiration"}
    twin = next(e for e in kinds["aspiration"] if e["name"] == "Twin Turbo")
    assert twin["price_cr"] == 9000 and twin["source_option_id"] == 77
    assert twin["attrs"][0]["value"] == "Twin Turbo"
    assert [s["slot_type"] for s in twin["sub_tree"][0]["slots"]] == ["Twin Turbo", "Intake"]
    assert d["counts"]["conversion_entries"] == 3
    assert client.get("/api/cars/1/upgrades").status_code == 404


def test_which_cars_fit_a_part(client: TestClient) -> None:
    names = client.get("/api/parts/names", params={"slot": "Intake", "q": "race"}).json()
    assert names["items"] == [
        {
            "slot_type": "Intake",
            "name": "Race Intake",
            "cars": 2,
            "in_base": 2,
            "in_conversions": 1,
            "price_min": 1500.0,
            "price_max": 1500.0,
        }
    ]
    cars = client.get("/api/parts/cars", params={"slot": "Intake", "name": "Race Intake"}).json()
    assert cars["total"] == 2
    first = next(c for c in cars["cars"] if c["id"] == 9001)
    assert [o["via"] for o in first["offers"]] == [None, {"kind": "aspiration", "name": "Twin Turbo"}]
    twin = client.get("/api/parts/cars", params={"slot": "Twin Turbo", "name": "Race Twin Turbo"}).json()
    assert [c["id"] for c in twin["cars"]] == [9001]
    assert twin["cars"][0]["offers"][0]["manufacturer"] == "Testco"
    slots = {s["slot_type"]: s for s in client.get("/api/parts/slots").json()["slots"]}
    assert slots["Twin Turbo"]["cars"] == 1
    # Area filter: only names from slots in that area.
    area = slots["Intake"]["area"]
    in_area = client.get("/api/parts/names", params={"area": area}).json()["items"]
    assert in_area and {n["slot_type"] for n in in_area} <= {s for s, v in slots.items() if v["area"] == area}
    assert client.get("/api/parts/names", params={"area": "No such area"}).json()["total"] == 0


def test_engine_swap_browser(client: TestClient) -> None:
    e = client.get("/api/engine-swaps", params={"q": "v8"}).json()
    assert e["total"] == 1
    assert e["items"][0]["cars"] == 1 and e["items"][0]["from_car_id"] == 9002
    assert client.get("/api/engine-swaps", params={"q": "nothing-like-this"}).json()["total"] == 0
    cars = client.get("/api/engine-swaps/cars", params={"name": "Test V8", "game_name": "T V8"}).json()
    assert [c["id"] for c in cars["cars"]] == [9001]
    assert cars["cars"][0]["price_cr"] == 25000
