"""Local HTTP API (127.0.0.1 only): data status, validation results and the vehicle catalogue."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from fh6 import __version__
from fh6.api.builddb import router as builddb_router
from fh6.api.builds import router as builds_router
from fh6.api.cars import router as cars_router
from fh6.api.optimize import router as optimize_router
from fh6.api.telemetry import router as telemetry_router
from fh6.api.upgrades import router as upgrades_router
from fh6.config import get_paths
from fh6.db import SCHEMA_VERSION, connect

app = FastAPI(title="FH6 Ultimate", version=__version__)
app.include_router(cars_router)
app.include_router(upgrades_router)
app.include_router(builds_router)
app.include_router(telemetry_router)
app.include_router(optimize_router)
app.include_router(builddb_router)


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    paths = get_paths()
    runs: list[dict[str, Any]] = []
    catalog: dict[str, Any] = {"cars": 0, "import_run_id": None}
    if paths.database.exists():
        with connect(paths.database) as conn:
            r = conn.execute("SELECT count(*), max(import_run_id) FROM car").fetchone()
            catalog = {"cars": r[0], "import_run_id": r[1]}
            for r in conn.execute(
                "SELECT r.id, s.key AS source, s.name AS source_name, s.url, r.kind, r.started_at, r.finished_at, "
                "r.raw_path, r.file_sha256, r.file_bytes, r.source_generated, r.record_count, r.parser_version, "
                "r.status, r.summary_json FROM import_run r JOIN source s ON s.id = r.source_id "
                "ORDER BY r.id DESC LIMIT 50"
            ):
                row = dict(r)
                row["summary"] = json.loads(row.pop("summary_json") or "{}")
                runs.append(row)
    return {
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "data_dir": str(paths.data),
        "database_present": paths.database.exists(),
        "catalog": catalog,
        "runs": runs,
    }


@app.get("/api/runs/{run_id}/issues")
def run_issues(run_id: int, severity: str | None = None, limit: int = 200, offset: int = 0) -> dict[str, Any]:
    if severity not in (None, "error", "warning", "info"):
        raise HTTPException(400, "severity must be error, warning or info")
    limit = max(1, min(limit, 1000))
    paths = get_paths()
    if not paths.database.exists():
        raise HTTPException(404, "No database yet. Run `fh6 data fetch`.")
    with connect(paths.database) as conn:
        if conn.execute("SELECT 1 FROM import_run WHERE id=?", (run_id,)).fetchone() is None:
            raise HTTPException(404, f"Run {run_id} not found")
        where = "import_run_id = ?"
        params: list[object] = [run_id]
        if severity:
            where += " AND severity = ?"
            params.append(severity)
        total = conn.execute(f"SELECT count(*) FROM validation_issue WHERE {where}", params).fetchone()[0]
        by_code = [
            dict(r)
            for r in conn.execute(
                f"SELECT code, severity, count(*) AS n FROM validation_issue WHERE {where} "
                "GROUP BY code, severity ORDER BY CASE severity WHEN 'error' THEN 0 WHEN 'warning' THEN 1 "
                "ELSE 2 END, n DESC",
                params,
            )
        ]
        items = [
            {**dict(r), "value": json.loads(r["value_json"]) if r["value_json"] else None}
            for r in conn.execute(
                f"SELECT id, severity, code, record_id, path, message, value_json FROM validation_issue "
                f"WHERE {where} ORDER BY id LIMIT ? OFFSET ?",
                [*params, limit, offset],
            )
        ]
        for it in items:
            it.pop("value_json", None)
    return {"run_id": run_id, "total": total, "by_code": by_code, "items": items}


# Serve the built web app (web/dist) when present, so `fh6 serve` is a single local process.
_WEB_DIST = Path(__file__).resolve().parents[3] / "web" / "dist"
if _WEB_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=_WEB_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(404)
        return FileResponse(_WEB_DIST / "index.html")
