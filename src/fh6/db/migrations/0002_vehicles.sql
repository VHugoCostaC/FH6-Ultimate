-- Migration 2: vehicle catalogue (Phase 2).
--
-- Every car row comes from one import run (import_run.kind = 'import') of one validated raw file. Values are stored as
-- found in the source; NULL means the source has no value. What each column's value is (game data as stated by the
-- source, or the source's own estimate) is documented per field in fh6/catalog/fields.py and served by the API.
-- Runs with PRAGMA foreign_keys = OFF (see fh6/db/__init__.py), as SQLite's table-rebuild procedure requires.

-- import_run gains the 'import' kind. SQLite cannot alter a CHECK constraint, so the table is rebuilt.
CREATE TABLE import_run_new (
    id              INTEGER PRIMARY KEY,
    source_id       INTEGER NOT NULL REFERENCES source(id),
    kind            TEXT NOT NULL CHECK (kind IN ('fetch', 'validate', 'import')),
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    raw_path        TEXT NOT NULL,
    file_sha256     TEXT NOT NULL CHECK (length(file_sha256) = 64),
    file_bytes      INTEGER NOT NULL CHECK (file_bytes >= 0),
    source_generated TEXT,
    record_count    INTEGER,
    parser_version  TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('ok', 'ok_with_warnings', 'failed')),
    summary_json    TEXT NOT NULL DEFAULT '{}'
);
INSERT INTO import_run_new SELECT * FROM import_run;
DROP TABLE import_run;
ALTER TABLE import_run_new RENAME TO import_run;

CREATE TABLE car_class (
    code            TEXT PRIMARY KEY,           -- D, C, B, A, S1, S2, R, X
    sort            INTEGER NOT NULL,
    max_pi          INTEGER NOT NULL CHECK (max_pi BETWEEN 100 AND 999),
    max_index       REAL,
    color           TEXT,
    import_run_id   INTEGER NOT NULL REFERENCES import_run(id)
);

CREATE TABLE car (
    id              INTEGER PRIMARY KEY,        -- the source's car id
    import_run_id   INTEGER NOT NULL REFERENCES import_run(id),
    name            TEXT NOT NULL,
    year            INTEGER,
    make            TEXT,
    model           TEXT,
    country         TEXT,
    region          TEXT,
    type            TEXT,
    type_group      TEXT,
    rarity          TEXT,
    unlock_source   TEXT,                       -- source field 'source' (where the car is obtained)
    unlock_detail   TEXT,
    class_code      TEXT,
    pi              INTEGER CHECK (pi IS NULL OR pi BETWEEN 100 AND 999),
    max_pi          INTEGER CHECK (max_pi IS NULL OR max_pi BETWEEN 100 AND 999),
    max_class       TEXT,
    price_cr        REAL,
    added_update    INTEGER,
    added_date      TEXT,
    drive           TEXT,
    placement       TEXT,
    gears           INTEGER,
    ev              INTEGER,                    -- 0/1
    engine          TEXT,
    engine_game_name TEXT,
    engine_family   TEXT,
    engine_layout   TEXT,
    engine_diesel   INTEGER,
    engine_from     TEXT,
    engine_from_id  INTEGER,
    aspiration      TEXT,
    cylinders       INTEGER,
    displacement_l  REAL,
    power_kw        REAL,
    power_hp        REAL,
    power_rpm       REAL,
    torque_nm       REAL,
    torque_lbft     REAL,
    torque_rpm      REAL,
    redline_rpm     REAL,
    mass_kg         REAL,
    mass_lb         REAL,
    front_pct       REAL,
    kg_per_hp       REAL,
    top_kph         REAL,
    top_mph         REAL,
    t0_60_s         REAL,
    t0_100_s        REAL,
    accel_source    TEXT,
    qm_s            REAL,
    qm_mph          REAL,
    brake_60_m      REAL,
    brake_60_ft     REAL,
    brake_100_m     REAL,
    brake_100_ft    REAL,
    lat_g_60        REAL,
    lat_g_120       REAL,
    r_speed         REAL,
    r_handling      REAL,
    r_accel         REAL,
    r_launch        REAL,
    r_braking       REAL,
    r_offroad       REAL,
    tire_front      TEXT,
    tire_rear       TEXT,
    unobtainable    INTEGER,
    autoshow        INTEGER,
    wheelspin       INTEGER,
    dlc             TEXT,                       -- the source gives a pack name or a boolean ('yes'/'no')
    barn_find       INTEGER,
    treasure        INTEGER,
    reward          INTEGER
);
CREATE INDEX ix_car_class ON car(class_code, pi);
CREATE INDEX ix_car_make ON car(make);

CREATE TABLE car_drive_swap (
    car_id          INTEGER NOT NULL REFERENCES car(id) ON DELETE CASCADE,
    drive           TEXT NOT NULL,
    PRIMARY KEY (car_id, drive)
);

CREATE TABLE car_engine_swap (
    car_id          INTEGER NOT NULL REFERENCES car(id) ON DELETE CASCADE,
    seq             INTEGER NOT NULL,           -- order in the source list
    name            TEXT,
    game_name       TEXT,
    family          TEXT,
    layout          TEXT,
    cylinders       INTEGER,
    aspiration      TEXT,
    displacement_l  REAL,
    diesel          INTEGER,
    from_car        TEXT,
    from_car_id     INTEGER,
    power_hp        REAL,
    power_kw        REAL,
    torque_nm       REAL,
    torque_lbft     REAL,
    price_cr        REAL,
    PRIMARY KEY (car_id, seq)
);

CREATE TABLE car_torque_curve (
    car_id          INTEGER NOT NULL REFERENCES car(id) ON DELETE CASCADE,
    idx             INTEGER NOT NULL,
    rpm             REAL NOT NULL,
    torque_nm       REAL NOT NULL,
    power_kw        REAL NOT NULL,
    PRIMARY KEY (car_id, idx)
);
