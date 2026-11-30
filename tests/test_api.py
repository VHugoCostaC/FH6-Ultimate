from __future__ import annotations

import json
from pathlib import Path

import synthetic
from fastapi.testclient import TestClient

from fh6.api.app import app
from fh6.config import get_paths
from fh6.pipeline.runs import run_validate


def test_meta_without_database(data_dir: Path) -> None:
    r = TestClient(app).get("/api/meta")
    assert r.status_code == 200
    assert r.json()["database_present"] is False
    assert r.json()["runs"] == []


def test_meta_and_issues_after_validation(data_dir: Path, tmp_path: Path) -> None:
    doc = synthetic.document()
    doc["cars"][0]["lb"] = 1
    raw = tmp_path / "doc.json"
    raw.write_text(json.dumps(doc), encoding="utf-8")
    out = run_validate(get_paths(), raw)
    c = TestClient(app)
    meta = c.get("/api/meta").json()
    assert meta["runs"][0]["id"] == out.run_id
    assert meta["runs"][0]["status"] == "ok_with_warnings"
    issues = c.get(f"/api/runs/{out.run_id}/issues", params={"severity": "warning"}).json()
    assert issues["total"] >= 1
    assert any(i["code"] == "car.unit_mismatch" for i in issues["items"])
    assert c.get("/api/runs/999/issues").status_code == 404
    assert c.get(f"/api/runs/{out.run_id}/issues", params={"severity": "bad"}).status_code == 400
