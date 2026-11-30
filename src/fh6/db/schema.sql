-- FH6 Ultimate local database. Schema version is tracked with PRAGMA user_version (see fh6/db/__init__.py).
-- Phase 1 holds provenance only: which source files were fetched/validated and what the validation found.
-- Car, stat and upgrade tables arrive in Phases 2 and 3.

CREATE TABLE IF NOT EXISTS source (
    id          INTEGER PRIMARY KEY,
    key         TEXT NOT NULL UNIQUE,          -- e.g. 'milleni_json'
    name        TEXT NOT NULL,
    url         TEXT NOT NULL,
    terms_note  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_run (
    id              INTEGER PRIMARY KEY,
    source_id       INTEGER NOT NULL REFERENCES source(id),
    kind            TEXT NOT NULL CHECK (kind IN ('fetch', 'validate')),
    started_at      TEXT NOT NULL,             -- ISO 8601 UTC
    finished_at     TEXT,
    raw_path        TEXT NOT NULL,             -- path of the raw file, relative to the data directory
    file_sha256     TEXT NOT NULL CHECK (length(file_sha256) = 64),
    file_bytes      INTEGER NOT NULL CHECK (file_bytes >= 0),
    source_generated TEXT,                     -- the source's own generation date, when it states one
    record_count    INTEGER,
    parser_version  TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('ok', 'ok_with_warnings', 'failed')),
    summary_json    TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS validation_issue (
    id              INTEGER PRIMARY KEY,
    import_run_id   INTEGER NOT NULL REFERENCES import_run(id) ON DELETE CASCADE,
    severity        TEXT NOT NULL CHECK (severity IN ('error', 'warning', 'info')),
    code            TEXT NOT NULL,
    record_id       TEXT,                      -- source record id (car id) when the issue concerns one record
    path            TEXT NOT NULL,             -- JSON path inside the source file
    message         TEXT NOT NULL,
    value_json      TEXT                       -- offending value, JSON-encoded, never "corrected"
);

CREATE INDEX IF NOT EXISTS ix_issue_run ON validation_issue(import_run_id, severity);
