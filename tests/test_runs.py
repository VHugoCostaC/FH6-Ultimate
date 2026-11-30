from __future__ import annotations

import http.server
import json
import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
import synthetic

from fh6.config import get_paths
from fh6.pipeline.runs import run_fetch, run_validate
from fh6.pipeline.sources.base import Manifest, sha256_file


@pytest.fixture
def served_doc(tmp_path: Path) -> Iterator[tuple[str, bytes]]:
    body = json.dumps(synthetic.document()).encode()
    (tmp_path / "www").mkdir()
    (tmp_path / "www" / "fh6_cars.json").write_bytes(body)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):  # type: ignore[no-untyped-def]
            super().__init__(*a, directory=str(tmp_path / "www"), **k)

        def log_message(self, *a):  # type: ignore[no-untyped-def]
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}/fh6_cars.json", body
    finally:
        srv.shutdown()


def test_fetch_records_provenance(data_dir: Path, served_doc: tuple[str, bytes]) -> None:
    url, body = served_doc
    raw, manifest = run_fetch(get_paths(), url=url)
    assert raw.read_bytes() == body
    assert manifest.sha256 == sha256_file(raw)
    assert manifest.file_bytes == len(body)
    assert manifest.url == url
    assert Manifest.read(raw) == manifest
    conn = sqlite3.connect(get_paths().database)
    row = conn.execute("SELECT kind, file_sha256, status FROM import_run").fetchone()
    assert row == ("fetch", manifest.sha256, "ok")


def test_validate_writes_db_and_reports(data_dir: Path, served_doc: tuple[str, bytes]) -> None:
    url, _ = served_doc
    raw, _ = run_fetch(get_paths(), url=url)
    out = run_validate(get_paths(), raw)
    assert out.result.issues.status == "ok"
    assert out.report_md.exists() and out.report_json.exists()
    assert "Status: ok" in out.report_md.read_text(encoding="utf-8")
    # The first validation is #1 even though the fetch took import run #1.
    assert (out.run_id, out.validation_no) == (2, 1)
    assert out.report_md.name == "validation_0001_run0002.md"
    assert out.report_md.read_text(encoding="utf-8").startswith("# Validation report #1\n")
    again = run_validate(get_paths(), raw)
    assert (again.run_id, again.validation_no) == (3, 2)
    conn = sqlite3.connect(get_paths().database)
    kinds = [r[0] for r in conn.execute("SELECT kind FROM import_run ORDER BY id")]
    assert kinds == ["fetch", "validate", "validate"]
    n_issues = conn.execute(
        "SELECT count(*) FROM validation_issue WHERE import_run_id=?", (out.run_id,)
    ).fetchone()
    assert n_issues[0] == len(out.result.issues.issues)


def test_validate_refuses_a_modified_raw_file(data_dir: Path, served_doc: tuple[str, bytes]) -> None:
    url, _ = served_doc
    raw, _ = run_fetch(get_paths(), url=url)
    raw.write_text(raw.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(RuntimeError, match="no longer matches its manifest"):
        run_validate(get_paths(), raw)


def test_failed_status_is_recorded(data_dir: Path, tmp_path: Path) -> None:
    doc = synthetic.document()
    doc["meta"]["carCount"] = 99
    raw = tmp_path / "bad.json"
    raw.write_text(json.dumps(doc), encoding="utf-8")
    out = run_validate(get_paths(), raw)
    assert out.result.issues.status == "failed"
    conn = sqlite3.connect(get_paths().database)
    assert conn.execute("SELECT status FROM import_run WHERE id=?", (out.run_id,)).fetchone()[0] == "failed"


def test_latest_raw_file_ignores_manifests(data_dir: Path, served_doc: tuple[str, bytes]) -> None:
    import os

    from fh6.cli import main
    from fh6.pipeline.sources.base import manifest_path
    from fh6.pipeline.sources.milleni import latest_raw_file

    url, _ = served_doc
    raw, _ = run_fetch(get_paths(), url=url)
    m = manifest_path(raw)
    st = raw.stat()
    os.utime(m, (st.st_atime, st.st_mtime + 10))  # the manifest is written after the raw file
    (raw.parent / "fh6_cars_notes.json").write_text("{}", encoding="utf-8")
    assert latest_raw_file(get_paths().raw) == raw
    assert main(["data", "import"]) == 0
