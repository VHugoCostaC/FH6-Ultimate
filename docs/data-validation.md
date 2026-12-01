# Data validation (Phase 1)

`fh6 data fetch` downloads the milleni raw JSON (doc 01 §2) into `data/raw/milleni/`, writes a provenance manifest
next to it (URL, UTC fetch time, size, SHA-256, HTTP Last-Modified/ETag) and validates it. `fh6 data validate`
re-validates the latest (or a given) file. Every run is recorded in `data/fh6.sqlite` (`import_run`,
`validation_issue`) and produces `data/reports/validation_NNNN_runMMMM.{md,json}`.

Principles: rules **report**, they never correct, fill or drop values. Missing values stay empty and are counted. A raw
file whose SHA-256 no longer matches its manifest is refused.

## Severity

- **error**: the document or a record cannot be trusted structurally (parse failure, duplicate id, count mismatch,
  PI outside 100–999, curve arrays of unequal length). Run status `failed`.
- **warning**: an internal inconsistency in the source (unit pair disagreement, class vs PI, mass mismatch, …).
  Status `ok_with_warnings`.
- **info**: facts worth knowing (empty fields and their counts).

## Rules

| Code | Severity | Check |
|---|---|---|
| `doc.not_object`, `doc.missing_key`, `doc.cars_not_list` | error | top-level shape: `meta`, `classes`, `cars` |
| `doc.unknown_key`, `meta.unknown_key` | warning | keys not in the observed format (kept, not interpreted) |
| `meta.car_count_mismatch` | error | `meta.carCount` equals the number of car records |
| `classes.order` | error | class `maxPi` strictly increasing by class id |
| `classes.names_changed`, `classes.top_not_999` | warning | class set differs from the one documented on 2026-11-30 |
| `car.parse_error` | error | record does not match the typed model (other records still parsed) |
| `car.missing_key`, `car.unknown_key` | warning | per-key, aggregated over all cars |
| `car.duplicate_id` / `car.duplicate_name` | error / warning | identity |
| `car.pi_out_of_range` | error | `pi`, `maxPi` within 100–999 |
| `car.class_mismatch` | warning | `cls`/`maxCls` match the source's own class table for `pi`/`maxPi` |
| `car.maxpi_below_pi` | warning | quick-upgrade ceiling not below stock PI |
| `car.unit_mismatch`, `car.unit_pair_incomplete` | warning | kW↔hp, N·m↔lb-ft, kg↔lb, mph↔km/h, braking m↔ft agree within 1 % or 1 unit |
| `car.unknown_drive`, `car.unknown_drive_swap`, `car.drive_swap_is_stock` | warning | drive values in {FWD, RWD, AWD}; a swap differs from stock |
| `car.range` | warning | front % in 0–100, ratings 0–10, lateral g 0–5, price ≥ 0, gears 1–12, year ≥ 1880 |
| `car.engine_hp_mismatch` | warning | `engineInfo.hp` equals car `hp` |
| `curve.length_mismatch` | error | rpm/nm/kw arrays have equal length |
| `curve.rpm_not_increasing`, `curve.power_torque_inconsistent`, `curve.peak_mismatch`, `curve.peak_hp_mismatch` | warning | kW = N·m × rpm × 2π/60/1000 within rounding; peak matches the curve and the car |
| `upgrade.stock_count` | warning | exactly one stock option per slot; **zero is allowed for a slot that a conversion adds** |
| `conversion.stock_count` | warning | exactly one stock entry per conversion list |
| `upgrade.duplicate_option_id`, `upgrade.negative_price`, `upgrade.stock_has_price` | warning | option sanity |
| `upgrade.bad_percent`, `upgrade.non_numeric_attr` | warning | `Torque gain` is a signed percentage; numeric attributes are numbers |
| `car.mass_mismatch` | warning | stock weight-reduction `Total mass (kg)` equals car `kg` (±0.2 % or 1 kg) |
| `car.null_value` | info | per field, number of cars where it is empty |

## Check against the real file (2026-11-30)

The Python importer could not download the real file from the cloud build environment (its network blocks the host),
and Hugo's Downloads folder was not shared. As an interim check, the same rules were run **as a JavaScript port inside
Hugo's browser** on the live file (675 cars, generated 2026-11-02). Results:

- No type conflicts with the typed model; `meta.carCount` matches; no class, unit-pair, drive, curve or attribute warnings.
- 563 slots inside aspiration-conversion sub-trees have no stock option (Twin Turbo 191, Positive Displacement
  Supercharger 151, Single Turbo 119, Centrifugal Supercharger 102). These are slots the conversion **adds**, so the rule
  was refined to accept zero stock options there. One "Intake Manifold / Throttle Body" sub-tree (car 4259) also has none.
- **43 cars** where the stock "Total mass (kg)" differs from the car's `kg` by up to ~20 kg (e.g. car 383: 1569 vs 1549).
  Reported as warnings; which value matches the game is unknown until measured in game.
- 99 cars have `presets` (title, description, list of part names). Kept as-is; not interpreted in Phase 1.

The authoritative result is the Python run on Hugo's machine: `fh6 data fetch` (and `pytest -m realdata`).
