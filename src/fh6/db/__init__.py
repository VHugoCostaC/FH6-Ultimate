"""SQLite access. One file, foreign keys on, numbered migrations tracked with PRAGMA user_version."""

from __future__ import annotations

import re
import sqlite3
from importlib import resources
from pathlib import Path

_MIGRATION_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def _migrations() -> list[tuple[int, str]]:
    files = resources.files("fh6.db").joinpath("migrations")
    found = []
    for f in files.iterdir():
        m = _MIGRATION_RE.match(f.name)
        if m:
            found.append((int(m.group(1)), f.read_text(encoding="utf-8")))
    found.sort()
    if [v for v, _ in found] != list(range(1, len(found) + 1)):
        raise RuntimeError(f"Migration numbers are not contiguous: {[v for v, _ in found]}")
    return found


MIGRATIONS = _migrations()
SCHEMA_VERSION = len(MIGRATIONS)


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    migrate(conn)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    """Apply pending migrations, each in its own transaction.

    Foreign keys are switched off while migrating (SQLite's table-rebuild procedure needs it; the setting cannot change
    inside a transaction), and the result is checked with foreign_key_check before each commit.
    """
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current > SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema version {current} is newer than this program ({SCHEMA_VERSION}). Update FH6 Ultimate."
        )
    if current == SCHEMA_VERSION:
        return
    conn.execute("PRAGMA foreign_keys = OFF")
    for version, sql in MIGRATIONS[current:]:
        try:
            conn.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {version};")
            bad = conn.execute("PRAGMA foreign_key_check").fetchall()
            if bad:
                raise RuntimeError(
                    f"Migration {version} left broken foreign keys: {[tuple(r) for r in bad][:5]}"
                )
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
