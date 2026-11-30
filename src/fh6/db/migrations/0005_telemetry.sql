-- Migration 5: Data Out telemetry captures (Phase 4b).
-- One row per saved capture. The PI and the car identity are what the game sent; the parts are the build's declaration.

CREATE TABLE telemetry_capture (
    id              INTEGER PRIMARY KEY,
    build_id        INTEGER NOT NULL REFERENCES build(id) ON DELETE CASCADE,
    parts_sha1      TEXT NOT NULL CHECK (length(parts_sha1) = 40),
    started_at      TEXT NOT NULL,
    ended_at        TEXT NOT NULL,
    port            INTEGER NOT NULL,
    packets         INTEGER NOT NULL,
    driving_packets INTEGER NOT NULL,
    packet_sizes_json TEXT NOT NULL,
    car_ordinal     INTEGER,
    car_class_index INTEGER,
    pi              INTEGER,
    drivetrain_type INTEGER,
    num_cylinders   INTEGER,
    car_group       INTEGER,
    engine_max_rpm  REAL,
    peak_power_w    REAL,
    peak_power_rpm  REAL,
    peak_torque_nm  REAL,
    peak_torque_rpm REAL,
    checks_json     TEXT NOT NULL,
    confirmed_json  TEXT NOT NULL DEFAULT '[]',  -- checks the user confirmed despite a mismatch
    raw_path        TEXT                         -- recorded packets, relative to the data directory
);
CREATE INDEX ix_capture_build ON telemetry_capture(build_id);

ALTER TABLE observation ADD COLUMN capture_id INTEGER REFERENCES telemetry_capture(id) ON DELETE SET NULL;
