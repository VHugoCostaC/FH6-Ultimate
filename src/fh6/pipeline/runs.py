"""Pipeline runs: fetch, validate and import, each recorded as an import_run with its issues."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fh6.config import Paths
from fh6.db import connect
from fh6.pipeline.load.milleni import PARSER_VERSION as LOAD_VERSION
from fh6.pipeline.load.milleni import load_catalog
from fh6.pipeline.report import write_reports
from fh6.pipeline.sources import milleni
from fh6.pipeline.sources.base import Manifest, SourceInfo, manifest_path, sha256_file
from fh6.pipeline.validate.milleni import PARSER_VERSION, ValidationResult, validate_document


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _source_id(conn: sqlite3.Connection, src: SourceInfo) -> int:
    conn.execute(
        "INSERT INTO source(key, name, url, terms_note) VALUES (?,?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET name=excluded.name, url=excluded.url, terms_note=excluded.terms_note",
        (src.key, src.name, src.url, src.terms_note),
    )
    row = conn.execute("SELECT id FROM source WHERE key=?", (src.key,)).fetchone()
    return int(row[0])


def _rel(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def run_fetch(paths: Paths, url: str = milleni.SOURCE.url) -> tuple[Path, Manifest]:
    paths.ensure()
    started = _now()
    raw_file, manifest = milleni.fetch(paths.raw, url=url)
    with connect(paths.database) as conn:
        sid = _source_id(conn, milleni.SOURCE)
        conn.execute(
            "INSERT INTO import_run(source_id, kind, started_at, finished_at, raw_path, file_sha256, file_bytes, "
            "parser_version, status, summary_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                sid,
                "fetch",
                started,
                _now(),
                _rel(raw_file, paths.data),
                manifest.sha256,
                manifest.file_bytes,
                PARSER_VERSION,
                "ok",
                json.dumps({"url": url, "http_last_modified": manifest.http_last_modified}),
            ),
        )
    return raw_file, manifest


@dataclass
class ValidateOutcome:
    run_id: int
    validation_no: int
    result: ValidationResult
    report_md: Path
    report_json: Path
    sha256: str


def run_validate(paths: Paths, raw_file: Path) -> ValidateOutcome:
    paths.ensure()
    started = _now()
    digest = sha256_file(raw_file)
    if manifest_path(raw_file).exists():
        recorded = Manifest.read(raw_file).sha256
        if recorded != digest:
            raise RuntimeError(
                f"{raw_file.name} no longer matches its manifest (sha256 {digest[:12]} vs {recorded[:12]}). "
                "The raw file was modified after download; fetch it again."
            )
    with raw_file.open("r", encoding="utf-8") as f:
        doc: Any = json.load(f)
    result = validate_document(doc)

    summary = {"counts": result.issues.counts(), "stats": result.stats}
    with connect(paths.database) as conn:
        sid = _source_id(conn, milleni.SOURCE)
        cur = conn.execute(
            "INSERT INTO import_run(source_id, kind, started_at, finished_at, raw_path, file_sha256, file_bytes, "
            "source_generated, record_count, parser_version, status, summary_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                sid,
                "validate",
                started,
                _now(),
                _rel(raw_file, paths.data),
                digest,
                raw_file.stat().st_size,
                result.stats.get("source_generated"),
                result.stats.get("car_records"),
                PARSER_VERSION,
                result.issues.status,
                json.dumps(summary),
            ),
        )
        run_id = int(cur.lastrowid or 0)
        validation_no = int(
            conn.execute(
                "SELECT count(*) FROM import_run WHERE kind='validate' AND id<=?", (run_id,)
            ).fetchone()[0]
        )
        conn.executemany(
            "INSERT INTO validation_issue(import_run_id, severity, code, record_id, path, message, value_json) "
            "VALUES (?,?,?,?,?,?,?)",
            [
                (run_id, i.severity, i.code, i.record_id, i.path, i.message, i.value_json())
                for i in result.issues.issues
            ],
        )
    md, js = write_reports(paths.reports, run_id, validation_no, raw_file.name, digest, result)
    return ValidateOutcome(run_id, validation_no, result, md, js, digest)


class ImportRefused(RuntimeError):
    """The raw file failed validation, so nothing was imported."""


@dataclass
class ImportOutcome:
    validation: ValidateOutcome
    run_id: int
    counts: dict[str, int]


def run_import(paths: Paths, raw_file: Path) -> ImportOutcome:
    """Validate the raw file, then replace the vehicle catalogue with its cars.

    A file whose validation fails is not imported (the catalogue stays as it was). Warnings do not block the import;
    they stay listed in the validation report.
    """
    validation = run_validate(paths, raw_file)
    result = validation.result
    if result.issues.status == "failed":
        raise ImportRefused(
            f"Validation #{validation.validation_no} failed; nothing was imported. See {validation.report_md}"
        )
    started = _now()
    with connect(paths.database) as conn:
        sid = _source_id(conn, milleni.SOURCE)
        cur = conn.execute(
            "INSERT INTO import_run(source_id, kind, started_at, raw_path, file_sha256, file_bytes, "
            "source_generated, record_count, parser_version, status, summary_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                sid,
                "import",
                started,
                _rel(raw_file, paths.data),
                validation.sha256,
                raw_file.stat().st_size,
                result.stats.get("source_generated"),
                len(result.cars),
                LOAD_VERSION,
                "ok",
                "{}",
            ),
        )
        run_id = int(cur.lastrowid or 0)
        counts = load_catalog(conn, run_id, result.classes, result.cars)
        # Every option in the raw file must land in the database: compare with the validator's own count.
        for key in ("upgrade_options", "conversion_entries", "conversion_subtree_options"):
            if counts[key] != result.stats.get(key):
                raise RuntimeError(
                    f"Import count mismatch for {key}: loaded {counts[key]}, file has {result.stats.get(key)}. "
                    "Nothing was imported."
                )
        conn.execute(
            "UPDATE import_run SET finished_at=?, summary_json=? WHERE id=?",
            (_now(), json.dumps({"validation_run_id": validation.run_id, "counts": counts}), run_id),
        )
    return ImportOutcome(validation, run_id, counts)
