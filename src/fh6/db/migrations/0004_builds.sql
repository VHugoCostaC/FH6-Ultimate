-- Migration 4: saved builds and in-game observations (Phase 4).
--
-- A build stores its choices by name (conversion kind + name, slot type + option name), not by catalogue row id, so it
-- survives a re-import of the source data. parts_sha1 is the build's fingerprint (fh6/engine/fingerprint.py); an
-- observation is valid only for the fingerprint it was recorded with, so changing a build never reuses an old
-- measurement.

CREATE TABLE build (
    id              INTEGER PRIMARY KEY,
    car_id          INTEGER NOT NULL,           -- source car id; no foreign key, so a re-import never deletes builds
    name            TEXT NOT NULL,
    notes           TEXT NOT NULL DEFAULT '',
    origin          TEXT NOT NULL DEFAULT 'user' CHECK (origin IN ('user', 'optimizer', 'ingame')),
    parts_sha1      TEXT NOT NULL CHECK (length(parts_sha1) = 40),
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX ix_build_car ON build(car_id);
CREATE INDEX ix_build_sha ON build(parts_sha1);

CREATE TABLE build_conversion (
    build_id        INTEGER NOT NULL REFERENCES build(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL,
    name            TEXT NOT NULL,
    PRIMARY KEY (build_id, kind)
);

CREATE TABLE build_part (
    build_id        INTEGER NOT NULL REFERENCES build(id) ON DELETE CASCADE,
    slot_type       TEXT NOT NULL,
    option_name     TEXT NOT NULL,
    source_option_id INTEGER,
    PRIMARY KEY (build_id, slot_type)
);

-- Ground truth from the game. Values are stored in the unit the user read them in; nothing is converted.
CREATE TABLE observation (
    id              INTEGER PRIMARY KEY,
    build_id        INTEGER NOT NULL REFERENCES build(id) ON DELETE CASCADE,
    parts_sha1      TEXT NOT NULL CHECK (length(parts_sha1) = 40),
    metric          TEXT NOT NULL CHECK (metric IN ('pi', 'power', 'torque', 'weight', 'front_pct', 'top_speed',
                        'r_speed', 'r_handling', 'r_accel', 'r_launch', 'r_braking', 'r_offroad')),
    value           REAL NOT NULL,
    unit            TEXT,
    method          TEXT NOT NULL CHECK (method IN ('ingame_screen', 'telemetry', 'save_import')),
    observed_at     TEXT NOT NULL,
    note            TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_observation_sha ON observation(parts_sha1, metric);
