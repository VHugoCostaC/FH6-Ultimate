"""SQLite access. One file, foreign keys on, schema applied idempotently."""

from __future__ import annotations

import sqlite3
from importlib import resources
from pathlib import Path

SCHEMA_VERSION = 1


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current > SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema version {current} is newer than this program ({SCHEMA_VERSION}). Update FH6 Ultimate."
        )
    if current < SCHEMA_VERSION:
        sql = resources.files("fh6.db").joinpath("schema.sql").read_text(encoding="utf-8")
        with conn:
            conn.executescript(sql)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
