# 03 — FH6 Ultimate architecture (proposal, awaiting approval)

Target: a local application on **Windows 11**, usable offline after the initial data import, built with **React + TypeScript
+ Vite** (UI), **Python** (data pipeline, calculation engine, optimizer, local API) and **SQLite** (single local database).

## 1. Guiding decisions

1. **One calculation engine, in Python, with no UI code.** The UI never computes PI, stats or builds; it asks the engine.
   This keeps the "calculations separate from UI" rule structural rather than a convention, and gives one tested source of
   truth. (Trade-off: the UI needs the local API running. A TypeScript port for instant client-side previews can come later,
   tested against the Python engine with shared golden files.)
2. **Every value carries provenance and a status.** Each stored number knows its source, import run, and whether it is
   `exact` (game data / in-game observation), `estimated` (model output, with model version and error band), or `missing`.
   Nulls stay null; the UI renders them as "unknown".
3. **Raw source files are never committed.** They are downloaded on Hugo's machine into `data/raw/` (git-ignored), hashed,
   and recorded in an import log.
4. **ForzaLabs is a behavioural reference only.** No ForzaLabs data enters the database (see the terms in doc 02 §6).
5. **Honest results.** The optimizer reports `EXHAUSTIVE` only when every candidate was evaluated or provably pruned; otherwise
   `HEURISTIC` with the search budget used. PI is labelled `ESTIMATED ±x` unless matched to in-game ground truth.

## 2. Repository layout

> Implementation note (Phase 0): the Python parts live in one package, `src/fh6/`, with subpackages
> `fh6.pipeline`, `fh6.db`, `fh6.api` (and later `fh6.engine`, `fh6.telemetry`) and a single `fh6` CLI. The
> logical split below is unchanged; it is one installable package instead of four folders.

```
FH6-Ultimate/
├─ docs/                       recon, data rules, architecture, roadmap, calculation assumptions (ASSUMPTIONS.md)
├─ pipeline/                   Python package fh6_pipeline
│  ├─ sources/                 one adapter per source: milleni_json.py, ingame_observations.py, (later) save_import.py
│  ├─ schema/                  pydantic models of each raw source format (strict; unknown keys reported)
│  ├─ validate/                field rules, unit checks, cross-source reconciliation reports
│  ├─ load/                    normalised writes into SQLite inside one transaction per import run
│  └─ cli.py                   `fh6 data fetch | validate | import | report`
├─ engine/                     Python package fh6_engine (pure functions, no I/O except through a repository interface)
│  ├─ model/                   Car, Slot, PartOption, Conversion, Build dataclasses
│  ├─ compat.py                resolves the slot set of a build (conversions → sub-trees), validates a build
│  ├─ effects/                 exact effects: torque curve × gains, mass, front weight, cost
│  ├─ perf/                    estimators (PI, ratings, top speed …), each versioned, each with an error model
│  ├─ optimize/                enumeration, dominance pruning, branch-and-bound, heuristic fallback
│  └─ tuning/                  advisory tuning calculator (documented heuristics only)
├─ telemetry/                  Python package fh6_telemetry: UDP Data Out listener, packet parser, capture sessions (doc 05)
├─ api/                        FastAPI app (127.0.0.1 only) exposing engine + DB; also serves the built UI
├─ web/                        React + TS + Vite app
├─ db/                         numbered migrations (src/fh6/db/migrations/NNNN_name.sql)
├─ tests/                      pytest (pipeline, engine, api), golden files, property tests
├─ scripts/                    dev.ps1, setup.ps1 (Windows), dev.sh
└─ data/                       git-ignored: raw/, fh6.sqlite, exports/
```

## 3. Database (SQLite) — core tables

```
source(id, name, kind, url, terms_note)
import_run(id, source_id, fetched_at, file_sha256, file_bytes, parser_version, status, report_json)

car_class(code PK, max_pi, max_index, sort)                         -- D … X from game data
car(id PK, source_car_id, import_run_id, name, make, model, year, country, type, type_group,
    rarity, unlock_source, price_cr, drive, placement, gears, ev, ...)
car_stock_stats(car_id, metric, value, unit, status{exact|converted_estimate|missing}, import_run_id)
car_torque_curve(car_id, engine_key, rpm, torque_nm, power_kw)
car_alias(car_id, alias, origin)                                     -- name mapping across sources

slot(code PK, area, part_key, category, shop_order)                  -- Intake, TwinTurbo, ...
part_option(id PK, car_id, slot_code, context_key, source_option_id, name, level, grade,
            is_stock, price_cr, mass_delta_kg, manufacturer, import_run_id)
part_option_attr(option_id, key, raw_value, num_value, unit)        -- "Torque gain" "+3.9%" 3.9 "%"
conversion(id PK, car_id, kind{engine|motor|drivetrain|aspiration|body}, option_id, donor_car_id, ...)
-- context_key ties an option to the conversion sub-tree it belongs to ("stock", "engine:3307002", "asp:twin")

build(id PK, car_id, name, notes, created_at, origin{user|optimizer|ingame})
build_part(build_id, slot_code, option_id)
observation(id PK, build_id, build_parts_sha1, metric, value, unit, observed_at,
            method{telemetry|ingame_screen|save_import}, capture_id, note)        -- ground truth, status MEASURED
telemetry_capture(id PK, build_id, started_at, ended_at, port, packets, car_ordinal, pi, car_class,
            drivetrain, num_cylinders, engine_max_rpm, peak_power_w, peak_torque_nm, result{ok|mismatch|aborted})
estimate(build_id, metric, value, model_name, model_version, err_typical, err_p90, computed_at)
```

Rules enforced at import: foreign keys on, `CHECK` constraints for units and ranges (PI 100–999, ratings 0–10, front %
0–100), uniqueness per (car, slot, context, option), and a rejected-records report instead of silent drops.

## 4. Calculation engine

### 4.1 Exact layer (deterministic, testable to the unit)
- **Slot resolution**: stock slot set → apply conversions in shop order (engine/motor → drivetrain → aspiration → body) →
  final slot set. A build is valid iff every chosen option belongs to the resolved slot set.
- **Power & torque**: stock (or donor) curve × product/sum of `Torque gain` attributes — the combination rule
  (multiplicative vs additive) is an open question to verify against in-game figures before release.
- **Mass, front weight, cost**: sums of option deltas; weight-reduction options expose absolute total mass in attrs,
  which is used as a cross-check.

### 4.2 Estimation layer (versioned, error-labelled)
- `PIEstimator` interface: `estimate(car, build) -> (pi, class, sigma, method)`.
- v0 strategy: **measurement-first**. If the exact build (same part-list hash) has a measured observation (telemetry,
  in-game screen or save import), use it and label it `MEASURED`. See [05-measured-data-capture.md](05-measured-data-capture.md).
- v1: an **independently written** physics + reference-lap model, calibrated with our own observations. The milleni
  description (doc 01 §2.5) shows such a model can reach ±1 PI typical error, but we write our own and fit our own
  coefficients; we do not port their code.
- Each estimator ships with a validation report (MAE, p90, n builds) regenerated by `pytest -m validation`.

### 4.3 Optimizer
Problem: choose one option per resolved slot (and conversion choices) to maximise an objective (e.g. a rating mix, a
lap-time proxy, or a user-weighted score) subject to `PI ≤ limit − margin`, optional budget, drivetrain, class, and locked
slots.

Algorithm plan:
1. Outer loop over conversion combinations (engine × aspiration × drivetrain × body). Typically tens to a few hundred.
2. **Dominance pruning per slot**: drop an option that is no better on any modelled effect and no cheaper in PI than another
   option of the same slot (exact for the exact layer; for PI uses the estimator's monotonicity, which must be tested).
3. **Branch-and-bound** over slots ordered by impact, with memoised partial states (cache keyed by resolved slot set +
   partial effect vector) and optimistic bounds on the objective.
4. If the remaining space exceeds a configured budget, switch to beam search / local search and **label the result
   `HEURISTIC`** with candidates evaluated and the bound gap.
5. Every result returns: installed parts, total cost, PI (with status and error band), all computed specs, search
   statistics, and engine/model versions.

Parallelism: `concurrent.futures.ProcessPoolExecutor` across conversion combinations (Windows-safe with `spawn`).

### 4.4 Tuning calculator
Advisory only. Inputs: weight, front %, power, drivetrain, tyre compound, ride/spring ranges where known. Formulas are
documented in `docs/ASSUMPTIONS.md` as community heuristics, each flagged *unverified for FH6*. Slider ranges for springs,
ARB, damping and aero are not in the accessible data [GAP]; they will need manual entry from the game per car.

## 5. Local API (FastAPI, bound to 127.0.0.1)

```
GET  /api/meta                         data version, import runs, model versions
GET  /api/cars?filters…                list with server-side filter/sort/paginate
GET  /api/cars/{id}                    detail incl. curve and resolved stock slots
GET  /api/cars/{id}/upgrades           full option tree incl. conversion sub-trees
GET  /api/parts/search?q=&slot=        "which cars can fit X"
POST /api/builds/evaluate              build → exact effects + estimates (+ validation errors)
POST /api/optimize                     constraints → job id; GET /api/optimize/{job} → progress/results
GET/POST/DELETE /api/builds            saved builds; POST /api/builds/compare
POST /api/observations                 record in-game ground truth for a build (manual entry)
POST /api/captures                     start a telemetry capture for a build; GET /api/captures/{id} live status/result
POST /api/tuning                       advisory tune
```

## 6. Web app (React + TypeScript + Vite)

- Libraries: React Router, TanStack Query (API cache), TanStack Table + virtualisation (675-row tables, 79k options),
  Zod (runtime validation of API responses), Tailwind CSS (dark automotive theme), uPlot or Recharts for torque curves.
- Pages: Vehicle database · Vehicle detail/specs · Upgrade catalog (per car tree + global part search) · Build calculator ·
  Optimizer · Build comparison · Tuning calculator · Performance analysis (class/PI distributions, power-to-weight) ·
  Data status (provenance, import runs, validation reports, model accuracy).
- Every estimated figure renders with an "EST ±x" badge; every missing figure renders as "unknown"; never a blank or 0.

## 7. Windows 11 setup and run

- Prerequisites: Python 3.12 via `uv`, Node.js 22 LTS or newer, Git. No admin rights, no Docker, no WSL needed.
- `scripts/setup.ps1`: `uv sync`, `npm ci` in `web/`.
- `fh6 data fetch` (downloads the milleni JSON into `data/raw/`, logs sha256) → `fh6 data import` → `data/fh6.sqlite`.
- Dev: `scripts/dev.ps1` runs FastAPI on 127.0.0.1:8765 and Vite on 5173 with a proxy.
- Daily use: `fh6 serve` serves the built UI and API from one process and opens the browser. Fully offline after import.
- Paths via `pathlib`, UTF-8 everywhere, no symlinks, CRLF-safe `.gitattributes`.

### Telemetry capture
A background UDP listener on 127.0.0.1 (user-chosen port outside 5200–5300) parses the FH6 Data Out packet (official
field list, doc 05), checks `CarOrdinal`/`DrivetrainType`/`NumCylinders` against the build being measured, and stores PI,
class and engine figures as `MEASURED` observations tied to the build's part-list hash. Windows Firewall may prompt once.

## 8. Testing strategy

| Layer | Tests |
|---|---|
| Pipeline | Schema tests on a small committed **synthetic** fixture (hand-written, clearly fake values, used only for parser tests), plus validation run against the real local file (`-m realdata`, skipped in CI). |
| Engine exact layer | Unit + property tests (Hypothesis): slot resolution invariants, mass/cost additivity, curve scaling. |
| Estimators | Validation suite against recorded in-game observations; reports MAE/p90; never asserted against another site's estimates. |
| Optimizer | Brute force vs branch-and-bound equality on small spaces; label correctness (`EXHAUSTIVE` only when complete). |
| Telemetry | Parser tests on recorded real packets (captured by Hugo), field-offset checks, mismatch detection. |
| API | FastAPI TestClient contract tests; Zod schemas generated from the OpenAPI spec. |
| UI | Vitest + Testing Library; a few Playwright smoke flows. |
