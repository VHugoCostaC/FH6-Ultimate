# FH6-Ultimate
A comprehensive local Forza Horizon 6 platform featuring a complete vehicle and upgrade database, advanced build optimization, PI calculations, tuning tools, and performance comparisons.

## Status

- **Phase 0 (foundations)**, **Phase 1 (data extraction and validation)**, **Phase 2 (vehicle database)**,
  **Phase 3 (upgrade catalogue)**, **Phase 4 (calculation engine and build calculator)** and **Phase 4b (exact PI
  capture from FH6 Data Out)** are implemented.
- PI of an upgraded build is shown only when measured in game (Data Out or typed in); there is no PI estimator yet.
- The optimizer and tuning come in later phases ([roadmap](docs/04-roadmap.md)).
- Nothing in this repository is game data. Source files are downloaded to your machine into `data/` (git-ignored).

## Quick start (Windows 11)

Prerequisites: [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv`) and Node.js 22 LTS or newer
(`winget install OpenJS.NodeJS.LTS`).

```powershell
.\scripts\setup.ps1          # Python env + web build
uv run fh6 data fetch        # download the source JSON, record provenance, validate, import the cars
uv run fh6 data import       # (re)validate and import the latest downloaded file
uv run fh6 data status       # list fetch/validation/import runs
uv run fh6 builds generate   # fill the build database (All builds page)
uv run fh6 serve             # http://127.0.0.1:8765  (home, cars, top cars, upgrades, build recommender/calculator, comparison, data sources)
uv run fh6 telemetry record  # optional: record Data Out packets (port 5607) and check the packet format
uv run pytest -m realdata    # optional: checks against the downloaded real file
```

Reports are written to `data/reports/validation_NNNN_runMMMM.md`. Set `FH6_DATA_DIR` to keep data elsewhere.

Development: `.\scripts\dev.ps1` (API with reload + Vite on http://127.0.0.1:5173).

## Layout

```
src/fh6/            Python package (CLI `fh6`)
  pipeline/         sources (download + manifest), schema (typed source model), validate (rules), load, runs, report
  catalog/          field labels, units and provenance status
  engine/           calculation engine: slot resolution, effects with status, PI policy, build fingerprint
  telemetry/        FH6 Data Out packet parser, capture sessions, UDP listener, record/inspect tools
  db/               SQLite numbered migrations
  api/              FastAPI app, loopback only; also serves web/dist
web/                React + TypeScript + Vite UI
tests/              pytest; synthetic fixtures (not game data)
docs/               research, architecture, roadmap, validation rules
```

## Documentation

1. [Reconnaissance of the reference sites](docs/01-reconnaissance.md)
2. [Data model, rules, PI and gaps](docs/02-data-rules-and-gaps.md)
3. [Architecture](docs/03-architecture.md)
4. [Development roadmap](docs/04-roadmap.md)
5. [Measured data capture (exact PI from the game)](docs/05-measured-data-capture.md)
6. [Vehicle database](docs/06-vehicle-database.md)
7. [Upgrade catalogue](docs/07-upgrade-catalogue.md)
8. [Calculation engine and build calculator](docs/08-build-calculator.md)
9. [Telemetry capture (exact PI)](docs/09-telemetry-capture.md)
10. [Build optimizer](docs/10-optimizer.md)
11. [PI estimate (uncalibrated)](docs/11-pi-estimate.md)
12. [Data validation rules and first results](docs/data-validation.md)
