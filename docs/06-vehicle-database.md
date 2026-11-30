# 06 — Vehicle database (Phase 2)

What `fh6 data import` stores, what each value means, and what the vehicle screens show.

## Import

`fh6 data fetch` now downloads, validates and imports in one go (`--no-import` stops after validation, `--no-validate`
after the download). `fh6 data import [--file X]` validates and imports a file already on disk.

- The import always validates first. A file whose validation **fails** (any error) is not imported and the existing
  catalogue stays untouched. Warnings and info notes do not block it; they stay in the validation report.
- The catalogue is a snapshot of one source file. An import replaces every car row in one transaction, so cars from two
  files are never mixed. Each car row carries the `import_run_id` it came from.
- Values are copied as found. Nothing is converted, rounded, or filled in: a missing value stays `NULL` and is shown as
  "—". Where the source gives both units (kg/lb, kW/hp, N·m/lb-ft, km/h/mph, m/ft), both are stored and the UI shows the
  source's figure for the chosen unit system rather than converting.
- Not stored: car images and make logos (they are URLs on the source site; the app is offline-first and does not
  hotlink). The upgrade tree and conversion sub-trees are stored since Phase 3; presets are not stored yet.

## Tables (migration 0002)

| Table | Content |
|---|---|
| `car_class` | Class code, PI ceiling, normalised index and colour, from the source's class table |
| `car` | One row per car: identity, availability, class/PI, drivetrain, engine, output, weight, performance, ratings, tyres, flags |
| `car_drive_swap` | Drivetrain swaps the source lists per car |
| `car_engine_swap` | Engine swaps the source lists per car (`swaps`), in source order, with donor car and price |
| `car_torque_curve` | The stock torque/power curve points (`detail.curve`) |

`import_run.kind` gained `import`. Migrations are numbered files in `src/fh6/db/migrations/` and run in order on first
connection; migration 2 rebuilds `import_run` (SQLite cannot change a CHECK constraint) and keeps every existing run and
validation issue.

## What each value is

Every column has a label, a unit and a status in `src/fh6/catalog/fields.py`, served at `GET /api/cars/fields` and shown
next to each value on the car page. The status repeats the **source's own statement**; we have not yet checked these values
against the game ourselves (that is what the Phase 4b measurements are for).

| Status | Fields | Meaning |
|---|---|---|
| `game` | everything not listed below | The game's stock figure, as stated by the source |
| `source_estimate` | 0-60, 0-100, quarter mile, braking 60-0 / 100-0 | Converted by the source from game data to the in-game stats screen; the source calls them estimates. Marked "≈ est." |
| `game_or_source_sim` | lateral g at 60 / 120 mph | Game data for most cars, the source's own simulation for a few, not marked per car. Marked "≈ est." |
| `source_derived` | kg/hp | Computed by the source from weight and power. Marked "derived" |

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/cars` | List. Filters: `q` (words matched in name, make, model, engine), `make`, `cls`, `type`, `drive` (stock), `drive_any` (stock or swap), `rarity`, `unlock`, `placement`, `country` (each repeatable), `ev`, `obtainable`, `pi_min/max`, `year_min/max`. `sort` (any list column), `order`, `limit` ≤ 1000, `offset`. Unknown values sort last in both directions. |
| `GET /api/cars/facets` | Distinct values with counts for the filter controls, PI and year ranges, class table |
| `GET /api/cars/fields` | Field labels, units and statuses |
| `GET /api/cars/{id}` | Every stored field, drivetrain swaps, engine swaps, curve, and the import it came from |

## Screens

- **Vehicles** (`#/vehicles`): search, class chips with counts, filters (make, type, drivetrain with an "incl. drivetrain
  swaps" switch, engine placement, rarity, where obtained, country, combustion/electric, obtainable), PI and year ranges,
  metric/imperial, sortable columns. Filters live in the URL, so back navigation and copied links keep them. The 675-row
  table renders directly; virtualisation is not needed at this size.
- **Car page** (`#/vehicles/<id>`): ratings, PI and quick-upgrade ceiling, output, weight, performance (estimates marked),
  torque and power curves as two charts on a shared rpm axis with a hover readout and a table view, engine swaps (linking
  to the donor car when the source names it), drivetrain swaps, engine, drivetrain, tyres, identity, availability, and the
  source file and import run.

## Parity with the reference sites (observable list/detail features)

| Feature | Status |
|---|---|
| List with class/PI, specs, ratings, price; sort and filter | Done |
| Drivetrain filter including swap options | Done |
| Car detail with specs, ratings, curve, engine swaps | Done |
| Car images | Not shown: source images are remote; not downloaded or hotlinked |
| Upgrade catalogue per car, part search | Done in Phase 3 ([07](07-upgrade-catalogue.md)) |
| Build editor, PI of upgraded builds | Phase 4 / 4b |
