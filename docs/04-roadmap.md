# 04 — Development roadmap (proposal, awaiting approval)

Each phase ends with tests passing, an updated `docs/ASSUMPTIONS.md`, and a short limitations report. Phases are ordered by
the priorities in the mission; later phases can start once their inputs are stable.

## Phase 0 — Foundations (small)
- Repo scaffolding: `pipeline/`, `engine/`, `api/`, `web/`, `db/`, `tests/`, `.gitignore` (incl. `data/`), `.gitattributes`.
- `uv` project, ruff, mypy, pytest; Vite + React + TS + ESLint; GitHub Actions running lint and tests (no real data in CI).
- `scripts/setup.ps1`, `scripts/dev.ps1`.
- **Exit:** empty app and API start on Windows 11 with one command.

## Phase 1 — Data extraction and validation (priority 1)
- `milleni_json` adapter: fetch the offered JSON to `data/raw/`, record URL, date, size, sha256.
- Strict pydantic schema of the raw format; report unknown/missing keys instead of ignoring them.
- Validation rules: units, ranges, unit round-trips (hp↔kW, lb↔kg), class vs PI vs class table, curve peak vs stated peak,
  option-level sanity (stock option present per slot, unique ids per context).
- Manual spot-check protocol: Hugo compares ~20 cars against the in-game stats screen; results stored as observations.
- Optional: compare stock PI/stats against ForzaLabs **by viewing public pages**, reported as a discrepancy list only.
- **Exit:** a validation report listing every rejected/suspicious record. No values invented or patched.

## Phase 2 — Vehicle database (priority 2) — implemented, see [06-vehicle-database.md](06-vehicle-database.md)
- SQLite schema + migrations for cars, stats, curves, classes, provenance.
- API: list (filters: make, type, class, PI range, year, drivetrain incl. swap options, rarity, availability, search) and detail.
- UI: vehicle table (sort/filter/virtualised), detail page with specs, ratings, torque curve, engine swap table.
- **Exit:** parity with the observable list/detail features of both reference sites using our own data.

## Phase 3 — Upgrade database (priority 3) — implemented, see [07-upgrade-catalogue.md](07-upgrade-catalogue.md)
- Normalised slots, options, attributes and conversion sub-trees (`context_key`).
- API + UI: per-car upgrade catalogue (tree and list), global "which cars fit part X" search, engine swap browser.
- **Exit:** every option in the raw file is reachable in the UI, with counts matching the raw totals (79,306 options at the
  2026-11-02 snapshot).

## Phase 4 — Upgrade calculation engine (priority 4) — implemented except the PI estimator, see [08-build-calculator.md](08-build-calculator.md)

> Status 2026-11-30: slot resolution, build validation, cost (exact), weight (estimated), torque/power (unverified rule,
> shown as a range), measured-value store and build calculator are done. The PI estimator is deferred until measured
> builds exist to fit and test it; until then PI is MEASURED, STOCK or UNKNOWN.

- Slot resolution and build validation (conversions, exclusions).
- Exact effects: power/torque curve, mass, front weight, cost. **Verify the gain-combination rule against in-game figures first.**
- Measured-value store and labels (MEASURED vs ESTIMATED) end to end.
- PI estimator v1 (own physics/lap model + calibration) with a validation report. Until its error is measured, the UI shows
  PI for upgraded builds as "estimated, accuracy not yet measured".
- Build calculator UI.
- **Exit:** exact figures match in-game observations; PI error documented (MAE, p90, n).

## Phase 4b — Telemetry capture (exact PI) — implemented, see [09-telemetry-capture.md](09-telemetry-capture.md); format verified on real packets (one car)
- UDP Data Out listener and parser (official FH6 field list), validated on real packets Hugo records.
- Verify the hypotheses: `CarOrdinal` = game car id, telemetry PI = upgrade-screen PI, byte order.
- "Measure in game" workflow per build, mismatch detection, guided full-throttle pull for peak power/torque.
- Manual entry form for values telemetry lacks (weight, ratings).
- Calibration report for the PI estimator using measured builds only.
- **Exit:** a build measured in game shows its exact PI labelled MEASURED; the estimator's error is reported from measured data.

## Phase 5 — Exhaustive build optimization (priority 5)
- Constraint model (PI limit + safety margin, class, budget, drivetrain, locked slots, objective presets).
- Enumeration with dominance pruning, branch-and-bound, memoisation, multiprocessing; heuristic fallback with honest labels.
- Background jobs with progress in the API; results list with full specs.
- **Exit:** branch-and-bound equals brute force on test cars small enough to brute-force; timings documented per class.
- **Status (2026-11-30):** done for power, weight and cost (doc 10); brute-force equality tested; synthetic timings
  documented, real-data timings via `fh6 optimize bench` still to run. Ranking by class uses an
  uncalibrated, always-labelled PI estimate (doc 11; Hugo's choice, no in-game measurement).

## Phase 6 — Tuning calculator (priority 6)
- Collect per-car tuning ranges (manual entry tool, since not in accessible data).
- Advisory formulas for pressures, gearing, springs, ARB, damping, aero, diff, each documented and marked unverified.
- **Exit:** calculator works with explicit inputs; no claim of optimality.

## Phase 7 — Comparison and performance analysis (priority 7)
- Car vs car, build vs build, build vs stock; diff tables and overlaid curves.
- Analysis views: PI/class distribution, power-to-weight, ratings radar, "best car for class X" using stock or optimizer data.

## Phase 8 — Automated testing hardening (priority 8, but tests are written in every phase)
- Coverage gates, property tests, golden files, Playwright flows, a `-m realdata` local validation run, regression tests for
  every discrepancy found.

## Phase 9 — Optional / needs a decision
- Local save import (Hugo's own save): potentially parts + exact PI + weight for every owned car at once (doc 05 §4). Needs our own parser of an undocumented format.
- Local extraction from the game's own database file, if Hugo owns the game and wants it.
- Windows packaging (single executable).

## Decisions needed from Hugo

1. Approve the architecture (Python engine + local FastAPI + React UI) or prefer a browser-only TypeScript engine.
2. Confirm the data policy: milleni JSON downloaded locally and never committed; ForzaLabs as behavioural reference only.
3. Whether you want to sign in to ForzaLabs yourself so its gated pages can be observed (I cannot enter passwords).
4. Whether you can provide in-game ground truth (PI and stats screenshots or values for a set of builds). Without it,
   upgraded-build PI stays an estimate with unmeasured error.
