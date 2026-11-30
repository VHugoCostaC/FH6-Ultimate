from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import test_upgrades
from fastapi.testclient import TestClient

from fh6.api.app import app
from fh6.config import get_paths
from fh6.pipeline.runs import run_import


@pytest.fixture
def c(data_dir: Path, tmp_path: Path) -> TestClient:
    raw = tmp_path / "doc.json"
    raw.write_text(json.dumps(test_upgrades.document()), encoding="utf-8")
    run_import(get_paths(), raw)
    return TestClient(app)


def calc(c: TestClient, **spec: Any) -> dict[str, Any]:
    r = c.post("/api/calc", json={"car_id": 9001, **spec})
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def ids(d: dict[str, Any]) -> tuple[dict[str, dict[str, int]], dict[str, dict[str, int]]]:
    conv = {k["kind"]: {e["name"]: e["id"] for e in k["entries"]} for k in d["conversions"]}
    opts = {s["slot_type"]: {o["name"]: o["id"] for o in s["options"]} for s in d["slots"]}
    return conv, opts


def test_stock_build(c: TestClient) -> None:
    d = calc(c)
    assert d["valid"] and d["problems"] == []
    assert [s["slot_type"] for s in d["slots"]] == [
        "Intake",
        "Weight Reduction",
        "Intake Manifold / Throttle Body",
    ]
    f = d["figures"]
    assert f["cost"] == {**f["cost"], "status": "EXACT", "value": 0}
    assert f["torque_nm"]["status"] == "EXACT" and f["torque_nm"]["value"] == d["car"]["torque_nm"]
    assert d["pi"]["status"] == "STOCK" and d["pi"]["pi"] == 350


def test_parts_change_cost_mass_and_torque_as_a_range(c: TestClient) -> None:
    _, opts = ids(calc(c))
    d = calc(
        c,
        parts={
            "Intake": opts["Intake"]["Race Intake"],
            "Weight Reduction": opts["Weight Reduction"]["Street Weight Reduction"],
            "Intake Manifold / Throttle Body": opts["Intake Manifold / Throttle Body"][
                "Sport Intake Manifold"
            ],
        },
    )
    f = d["figures"]
    assert f["cost"]["status"] == "EXACT" and f["cost"]["value"] == 1500 + 800 + 1200
    assert f["mass"]["status"] == "ESTIMATED"
    assert f["mass"]["value"] == pytest.approx(1200 - 2 - 20)
    assert f["mass"]["detail"]["weight_reduction_total_kg"] == 1180
    t = f["torque_nm"]
    assert (
        t["status"] == "UNVERIFIED" and t["value"] is None
    )  # never a single number while the rule is unverified
    stock = d["car"]["torque_nm"]
    assert t["low"] == pytest.approx(stock * 1.07)  # +4 % and +3 % added
    assert t["high"] == pytest.approx(stock * 1.04 * 1.03)  # multiplied
    assert d["pi"]["status"] == "UNKNOWN" and d["pi"]["pi"] is None


def test_conversion_changes_the_slot_set(c: TestClient) -> None:
    conv, opts = ids(calc(c))
    twin = conv["aspiration"]["Twin Turbo"]
    d = calc(c, conversions={"aspiration": twin})
    slots = {s["slot_type"]: s for s in d["slots"]}
    assert "Intake Manifold / Throttle Body" not in slots  # removed by the twin-turbo conversion
    assert slots["Twin Turbo"]["origin"] == "aspiration"
    assert not d["valid"]  # Twin Turbo has no stock option: a choice is required
    assert any(p["code"] == "part.choice_required" and p["slot_type"] == "Twin Turbo" for p in d["problems"])
    # The base-tree Intake option is not valid any more: the conversion brings its own Intake slot.
    d2 = calc(c, conversions={"aspiration": twin}, parts={"Intake": opts["Intake"]["Race Intake"]})
    assert any(p["code"] == "part.not_offered" for p in d2["problems"])
    _, opts2 = ids(d)
    twin_parts = {
        "Twin Turbo": opts2["Twin Turbo"]["Street Twin Turbo"],
        "Intake": opts2["Intake"]["Race Intake"],
    }
    ok = calc(c, conversions={"aspiration": twin}, parts=twin_parts)
    assert ok["valid"], ok["problems"]
    assert ok["figures"]["cost"]["value"] == 9000 + 4000 + 1500
    assert ok["figures"]["mass"]["value"] == pytest.approx(1200 + 25 + 5 - 2)


def test_invalid_choices(c: TestClient) -> None:
    d = calc(c, conversions={"aspiration": 999999}, parts={"Nope": 1})
    codes = {p["code"] for p in d["problems"]}
    assert {"conversion.not_offered", "part.slot_not_available"} <= codes
    assert not d["valid"] and d["pi"] is None
    assert c.post("/api/calc", json={"car_id": 1}).status_code == 404


def test_saved_build_and_measured_pi(c: TestClient) -> None:
    _, opts = ids(calc(c))
    parts = {"Intake": opts["Intake"]["Race Intake"]}
    spec: dict[str, Any] = {"car_id": 9001, "parts": parts}
    b = c.post("/api/builds", json={**spec, "name": "Race intake"}).json()
    bid = b["build"]["id"]
    assert b["spec"]["parts"] == {"Intake": opts["Intake"]["Race Intake"]}
    assert calc(c, parts=spec["parts"])["saved_builds"] == [{"id": bid, "name": "Race intake"}]

    assert c.post(f"/api/builds/{bid}/observations", json={"metric": "pi", "value": 1200}).status_code == 400
    assert (
        c.post(
            f"/api/builds/{bid}/observations", json={"metric": "power", "value": 200, "unit": "W"}
        ).status_code
        == 400
    )
    r = c.post(f"/api/builds/{bid}/observations", json={"metric": "pi", "value": 362})
    assert r.status_code == 200 and r.json()["observations"][0]["current"] is True
    d = calc(c, parts=spec["parts"])
    assert d["pi"]["status"] == "MEASURED" and d["pi"]["pi"] == 362 and d["pi"]["class_code"] == "D"
    assert c.get("/api/builds", params={"car_id": 9001}).json()["items"][0]["measured_pi"] == 362

    # Changing the build changes its fingerprint: the old measurement no longer applies.
    c.put(f"/api/builds/{bid}", json={"car_id": 9001, "name": "Stockish", "parts": {}})
    g = c.get(f"/api/builds/{bid}").json()
    assert g["observations"][0]["current"] is False
    assert calc(c, parts=spec["parts"])["pi"]["status"] == "MEASURED"  # still matches the old parts set

    assert (
        c.post("/api/builds", json={"car_id": 9001, "name": "bad", "parts": {"Nope": 1}}).status_code == 422
    )
    assert c.delete(f"/api/builds/{bid}").status_code == 200
    assert c.get(f"/api/builds/{bid}").status_code == 404


def test_saved_build_survives_reimport(c: TestClient, tmp_path: Path) -> None:
    conv, opts = ids(calc(c))
    twin = conv["aspiration"]["Twin Turbo"]
    d = calc(c, conversions={"aspiration": twin})
    _, opts2 = ids(d)
    spec: dict[str, Any] = {
        "car_id": 9001,
        "conversions": {"aspiration": twin},
        "parts": {
            "Twin Turbo": opts2["Twin Turbo"]["Race Twin Turbo"],
            "Intake": opts2["Intake"]["Race Intake"],
        },
    }
    bid = c.post("/api/builds", json={**spec, "name": "Twin"}).json()["build"]["id"]
    raw = tmp_path / "again.json"
    raw.write_text(json.dumps(test_upgrades.document()), encoding="utf-8")
    run_import(get_paths(), raw)  # new row ids
    g = c.get(f"/api/builds/{bid}").json()
    assert g["missing"] == []
    d2 = calc(c, **{k: v for k, v in g["spec"].items() if k != "car_id"})
    assert d2["valid"] and d2["figures"]["cost"]["value"] == 9000 + 9000 + 1500


def test_optimizer_api(c: TestClient) -> None:
    slots = c.get("/api/optimize/9001/slots").json()
    assert "Intake" in slots["defaults"]["max_power"]
    body: dict[str, Any] = {
        "objective": "max_power",
        "start": {"car_id": 9001},
        "vary_conversions": ["aspiration"],
    }
    r = c.post("/api/optimize", json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    assert [run["status"] for run in d["runs"]] == ["EXHAUSTIVE", "EXHAUSTIVE"]
    best = d["runs"][0]["results"][0]
    assert calc(c, **{k: v for k, v in best["spec"].items() if k != "car_id"})["valid"]
    assert best["pi"]["status"] == "UNKNOWN" and d["measured_builds"] == []

    # A saved build measured in game is listed with its PI checked against the limit.
    b = c.post("/api/builds", json={**best["spec"], "name": "Optimised"}).json()
    c.post(f"/api/builds/{b['build']['id']}/observations", json={"metric": "pi", "value": 480})
    d = c.post("/api/optimize", json={**body, "pi_limit": 450}).json()
    assert [m["name"] for m in d["measured_builds"]] == ["Optimised"]
    assert d["measured_builds"][0]["pi"]["within_limit"] is False
    assert best["fingerprint"] not in [r["fingerprint"] for r in d["runs"][0]["results"]]

    assert c.post("/api/optimize", json={**body, "objective": "fastest"}).status_code == 400
    assert c.post("/api/optimize", json={**body, "pi_limit": 50}).status_code == 422


def test_optimizer_bench_cli(c: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    from fh6.cli import main

    assert main(["optimize", "bench", "--budget", "20000"]) == 0
    out = capsys.readouterr().out
    assert "exhaustive" in out and "Report:" in out
    reports = list(get_paths().reports.glob("optimizer_bench_*.md"))
    assert reports and "| Class |" in reports[0].read_text(encoding="utf-8")
