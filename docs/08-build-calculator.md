# 08 — Calculation engine and build calculator (Phase 4)

The engine lives in `src/fh6/engine/` (pure Python, no UI). The API (`POST /api/calc`) and the Build calculator screen
only show what it returns, with its status.

## 1. What is calculated, and how far each figure can be trusted

| Figure | Status | How |
|---|---|---|
| Upgrade cost | **EXACT** | Sum of the source's shop prices of every non-stock part and conversion. If a part has no price, it counts as 0 and the status drops to ESTIMATED. (The source notes the game's own *parts value* differs on most engine swaps; this is the shop price.) |
| Weight | **ESTIMATED** | Stock weight + the `massKg` change of every non-stock part and conversion. The source reports this sum is within about 0.3 % of the game; not yet checked by us. The stock weight-reduction option's `Total mass (kg)` is shown as a cross-check. |
| Peak torque, peak power | **UNVERIFIED** (range) | Stock peak × the parts' `Torque gain`. How several gains combine (added or multiplied) is **not verified**, so both are computed and shown as a range; the UI never collapses it to one number. Also assumed: a gain scales the whole curve. With no gain selected the stock figure is EXACT (game data per the source). |
| Output after an engine or motor swap | **NOT_COMPUTED** | The source has no torque curve for the new engine. |
| PI | **MEASURED** / **STOCK** / **ESTIMATED** / **UNKNOWN** | See §3 and doc 11. An estimate is always labelled, with its range and typical error. |
| Ratings, top speed, 0-60, braking, front weight | not calculated | Need a physics model calibrated on measured builds (Phase 4b data). |

## 2. Slot resolution (which slots a build has)

Rule (`engine/resolve.py`). The structure is verified on the source data; the game behaviour is not yet verified:

1. Start from the car's base slots.
2. For each conversion kind, in shop order (engine, motor, drivetrain, aspiration, body), take the chosen entry (default:
   the stock entry). Remove every base slot whose type appears in the stock entry's sub-tree or in the chosen entry's
   sub-tree, then add the chosen entry's sub-tree slots.

This reproduces the source editor's behaviour (Twin Turbo adds Twin Turbo and Intercooler, removes Intake Manifold).

A build is **valid** when every chosen option belongs to a slot of the resolved set and every slot has a choice. A slot a
conversion adds may have no stock option, so the user must choose one. Warnings (shown but not blocking): an engine swap
together with an aspiration change, because the source lists aspiration options for the stock engine only.

## 3. PI: measurement first

`engine/pi.py`, v0:

- **MEASURED**: the exact build (same parts fingerprint) has a PI read in game → that value and its class.
- **STOCK**: no conversion and no part changed → the car's stock PI (game data per the source).
- **UNKNOWN** otherwise. There is deliberately no estimator yet: its error can only be measured against in-game builds.
  Once enough builds are measured (manually now, by Data Out in Phase 4b), an estimator can be fitted, and it must
  report its measured error (MAE, p90, n) next to every value.

## 4. Saved builds and measurements (migration 0004)

- `build` + `build_conversion` + `build_part` store choices **by name** (conversion kind + name, slot type + option name),
  so a build survives a re-import of the source data. On load, names are mapped back to the current catalogue; anything
  no longer present is listed as missing.
- `parts_sha1` is the build's fingerprint (`engine/fingerprint.py`): car + non-stock conversions + non-stock parts, by
  name.
- `observation`: a value read in game (`pi`, `power`, `torque`, `weight`, `front_pct`, `top_speed`, six ratings) in the
  unit it was read in, with method `ingame_screen` or `telemetry` (Data Out capture, doc 09); `save_import` is reserved. It belongs to the fingerprint it was
  recorded with: if the build's parts change, old measurements are kept but marked as being for an earlier version and
  no longer used. The calculator shows measured power, torque and weight next to the computed figures, which is how the
  torque-gain rule (§1) will be verified.

## 5. API

| Endpoint | Purpose |
|---|---|
| `POST /api/calc` | `{car_id, conversions: {kind: id}, parts: {slot_type: id}}` → resolved slots, problems, figures with status, PI, fingerprint, measured values, saved builds with the same parts |
| `GET/POST /api/builds`, `GET/PUT/DELETE /api/builds/{id}` | Saved builds (a build must be valid to save) |
| `POST /api/builds/{id}/observations`, `DELETE /api/observations/{id}` | In-game measurements (PI must be a whole number 100-999; units are checked per metric) |

## 6. Screen

**Build calculator** (`#/build`): saved builds with their measured PI, and car search. For a car (`#/build?car=<id>`, also
from each car page): conversions, then every slot of the resolved set with its options (price, weight change, torque
gain). The result panel shows PI with its status, the figures with their status badges and notes, and the problems. Save a
build, then enter the values read in game; the PI becomes MEASURED.
