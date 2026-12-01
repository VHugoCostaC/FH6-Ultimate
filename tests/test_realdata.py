"""Runs only on a machine where `fh6 data fetch` has downloaded the real file (never in CI)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fh6.config import get_paths
from fh6.db import connect
from fh6.pipeline.load.milleni import load_catalog
from fh6.pipeline.sources.milleni import latest_raw_file
from fh6.pipeline.validate.milleni import validate_document

RAW = latest_raw_file(get_paths().raw)
pytestmark = [pytest.mark.realdata, pytest.mark.skipif(RAW is None, reason="no real milleni file downloaded")]


def test_real_file_parses_every_car() -> None:
    assert RAW is not None
    doc = json.loads(RAW.read_text(encoding="utf-8"))
    res = validate_document(doc)
    errors = [i for i in res.issues.issues if i.severity == "error"]
    assert errors == [], errors[:5]
    assert res.stats["cars_parsed"] == res.stats["car_records"]


def test_real_file_imports_into_a_scratch_database(tmp_path: Path) -> None:
    """Loads every car into a throwaway database (the user's own database is not touched)."""
    assert RAW is not None
    doc = json.loads(RAW.read_text(encoding="utf-8"))
    res = validate_document(doc)
    conn = connect(tmp_path / "scratch.sqlite")
    with conn:
        cur = conn.execute(
            "INSERT INTO source(key, name, url, terms_note) VALUES ('t', 't', 't', 't') RETURNING id"
        )
        sid = cur.fetchone()[0]
        run_id = conn.execute(
            "INSERT INTO import_run(source_id, kind, started_at, raw_path, file_sha256, file_bytes, parser_version, "
            "status) VALUES (?, 'import', 'now', 'raw', ?, 0, 'test', 'ok') RETURNING id",
            (sid, "0" * 64),
        ).fetchone()[0]
        counts = load_catalog(conn, run_id, res.classes, res.cars)
    assert counts["cars"] == res.stats["car_records"]
    for key in ("upgrade_options", "conversion_entries", "conversion_subtree_options"):
        assert counts[key] == res.stats[key], key
    assert conn.execute("SELECT count(*) FROM car").fetchone()[0] == counts["cars"]
    conn.close()
