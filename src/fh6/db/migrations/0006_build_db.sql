-- Migration 6: the build database (one row per build), shown by the "All builds" page.
--
-- Rows come from two places: the build recommender run over every car and class cap (`fh6 builds generate`, source
-- 'recommender'), and the user's saved builds (source 'saved', refreshed when the list is read). Every figure keeps the
-- status the engine gave it (EXACT/ESTIMATED/UNVERIFIED/MEASURED/STOCK/UNKNOWN); values the engine does not model for a
-- modified build (ratings, braking, lateral g, front %, balance...) are simply not stored, so they show as missing.

CREATE TABLE build_db_run (
    id              INTEGER PRIMARY KEY,
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    optimizer_version TEXT NOT NULL,
    params_json     TEXT NOT NULL,
    cars            INTEGER NOT NULL DEFAULT 0,
    rows            INTEGER NOT NULL DEFAULT 0,
    incomplete      INTEGER NOT NULL DEFAULT 0,
    not_run         INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE build_db (
    id              INTEGER PRIMARY KEY,
    run_id          INTEGER REFERENCES build_db_run(id) ON DELETE CASCADE,
    source          TEXT NOT NULL CHECK (source IN ('recommender', 'saved')),
    build_id        INTEGER,                    -- saved build id (source 'saved')
    name            TEXT,                       -- saved build name
    car_id          INTEGER NOT NULL,
    objective       TEXT,
    rule            TEXT,                       -- torque-gain rule the result was found under (NULL: both agree)
    target_class    TEXT,                       -- the class cap the recommender searched under
    rank            INTEGER,
    search_status   TEXT,                       -- EXHAUSTIVE / INCOMPLETE
    fingerprint     TEXT NOT NULL CHECK (length(fingerprint) = 40),
    spec_json       TEXT NOT NULL,
    changes_json    TEXT NOT NULL,
    upgrade_count   INTEGER NOT NULL,
    pi              INTEGER,
    pi_low          INTEGER,
    pi_high         INTEGER,
    pi_status       TEXT NOT NULL,
    class_code      TEXT,
    cost_cr         REAL,
    cost_status     TEXT,
    mass_kg         REAL,
    mass_status     TEXT,
    power_kw        REAL,
    power_kw_low    REAL,
    power_kw_high   REAL,
    power_status    TEXT,
    torque_nm       REAL,
    torque_nm_low   REAL,
    torque_nm_high  REAL,
    torque_status   TEXT,
    drive           TEXT,                       -- stock drivetrain, or the one a drivetrain swap gives
    engine          TEXT,                       -- engine swap name when one is installed
    aspiration      TEXT,                       -- aspiration conversion name when one is installed
    tire_compound   TEXT,                       -- chosen tyre compound option when the car has that slot
    displacement_l  REAL                        -- stock displacement when the engine is unchanged; else NULL
);
CREATE INDEX ix_build_db_car ON build_db(car_id);
CREATE INDEX ix_build_db_class ON build_db(class_code);
CREATE INDEX ix_build_db_source ON build_db(source);
