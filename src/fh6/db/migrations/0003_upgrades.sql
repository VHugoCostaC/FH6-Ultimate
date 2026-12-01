-- Migration 3: upgrade catalogue (Phase 3).
--
-- Per car, the source lists upgrade slots ("types") grouped by area, each with its options, and five conversion lists
-- (engine, motor, drivetrain, aspiration, body). Each conversion entry carries its own sub-tree: the slots and options
-- that exist once that conversion is installed. An option row with conversion_id NULL belongs to the car's base tree;
-- otherwise it belongs to that conversion's sub-tree. Values are stored as found; ids from the source are kept but not
-- trusted to be unique (the validator reports repeats).

CREATE TABLE conversion (
    id                  INTEGER PRIMARY KEY,
    car_id              INTEGER NOT NULL REFERENCES car(id) ON DELETE CASCADE,
    kind                TEXT NOT NULL CHECK (kind IN ('engine', 'motor', 'drivetrain', 'aspiration', 'body')),
    seq                 INTEGER NOT NULL,           -- order in the source list
    source_option_id    INTEGER,
    name                TEXT NOT NULL,
    level               INTEGER,
    is_stock            INTEGER NOT NULL CHECK (is_stock IN (0, 1)),
    price_cr            REAL,
    mass_kg             REAL,                       -- source 'massKg': change in mass when installed
    manufacturer        TEXT,
    UNIQUE (car_id, kind, seq)
);

CREATE TABLE upgrade_option (
    id                  INTEGER PRIMARY KEY,
    car_id              INTEGER NOT NULL REFERENCES car(id) ON DELETE CASCADE,
    conversion_id       INTEGER REFERENCES conversion(id) ON DELETE CASCADE,
    area                TEXT NOT NULL,              -- e.g. 'Engine', 'Platform and Handling'
    slot_type           TEXT NOT NULL,              -- source 'type', e.g. 'Twin Turbo'
    part_key            TEXT NOT NULL,              -- source 'part', e.g. 'TwinTurbo'
    category            TEXT NOT NULL,
    slot_seq            INTEGER NOT NULL,           -- slot order within its area (base) or sub-tree (conversion)
    seq                 INTEGER NOT NULL,           -- option order within its slot
    source_option_id    INTEGER,
    name                TEXT NOT NULL,
    level               INTEGER,
    is_stock            INTEGER NOT NULL CHECK (is_stock IN (0, 1)),
    price_cr            REAL,
    mass_kg             REAL,
    manufacturer        TEXT
);
CREATE INDEX ix_option_car ON upgrade_option(car_id, conversion_id);
CREATE INDEX ix_option_slot_name ON upgrade_option(slot_type, name);
CREATE INDEX ix_option_conversion ON upgrade_option(conversion_id);

-- Attributes, one row per key. value_json keeps the source value exactly; num_value is filled only when the value is a
-- plain number or a signed percentage ('+3.9%' -> 3.9, unit '%'), so the parse is visible and reversible.
CREATE TABLE upgrade_attr (
    option_id           INTEGER REFERENCES upgrade_option(id) ON DELETE CASCADE,
    conversion_id       INTEGER REFERENCES conversion(id) ON DELETE CASCADE,
    key                 TEXT NOT NULL,
    value_json          TEXT NOT NULL,
    num_value           REAL,
    unit                TEXT,
    CHECK ((option_id IS NULL) <> (conversion_id IS NULL))
);
CREATE INDEX ix_attr_option ON upgrade_attr(option_id);
CREATE INDEX ix_attr_conversion ON upgrade_attr(conversion_id);
