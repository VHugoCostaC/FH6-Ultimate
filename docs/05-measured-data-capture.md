# 05 — Measured data capture (exact PI from the game)

Goal (Hugo, 2026-11-30): PI must be **exact**, not estimated. No public source publishes the exact PI of upgraded builds
together with their installed parts (docs 01 and 02). The only exact source is the game itself. This document covers
how FH6 Ultimate captures it.

## 1. FH6 "Data Out" telemetry — what is verified

Source: official Forza support article *"Forza Horizon 6 Data Out Documentation"*,
https://support.forza.net/hc/en-us/articles/51744149102611-Forza-Horizon-6-Data-Out-Documentation (read 2026-11-30;
the article carries no date).

[VERIFIED from the official article]

- Enabled in **Settings → HUD and Gameplay**: `Data Out` on/off, `Data Out IP Address` (127.0.0.1 supported),
  `Data Out IP Port`. Avoid ports **5200–5300** (used by the game itself).
- One-way UDP, **one fixed format** (no Sled/Dash choice), **324 bytes** stated, one packet per rendered frame.
- Sent **only while the player is driving**: not in menus, pause, replays, rewinds, or after a race ends.
- Car-identity block: `CarOrdinal` (S32, unique make/model id), `CarClass` (S32, 0 = D … 7 = X),
  **`CarPerformanceIndex` (S32, 100–999)**, `DrivetrainType` (S32, 0 FWD, 1 RWD, 2 AWD), `NumCylinders` (S32),
  `CarGroup` (U32, meaning not documented).
- Live values: `Power` (W), `Torque` (N·m), `Boost` (psi above atmospheric), `CurrentEngineRpm`, `EngineMaxRpm`,
  `EngineIdleRpm`, `Speed` (m/s), accelerations, velocities, suspension travel, tyre slip/temps, inputs, gear, lap times,
  position, plus FH6-only `SmashableVelDiff`, `SmashableMass`.
- Field order and types are listed in the article. Offsets computed from the listed sizes put `CarOrdinal` at byte 212,
  `CarPerformanceIndex` at 220, `Power` at 260, `Torque` at 264. The listed fields sum to 323 bytes against the stated
  324. **The parser must be validated on a real captured packet before it is trusted.**

[VERIFIED — what Data Out does NOT contain]

- No installed parts, no upgrade or build identifier, no tune settings.
- No weight, no front-weight %, no six ratings, no price.
- Power and torque are **instantaneous** values, not the peak figures shown in the upgrade screen.

[VERIFIED on real packets — Hugo's PC, 2026-11-30, one car; details in doc 09 §1]

- Packets are 324 bytes, **little-endian**, with the fields at the documented offsets.
- `CarOrdinal` equals the car id (1090 = 2009 Mercedes-Benz SL 65 AMG Black Series in our database).
- Telemetry reported PI 800 / class S1 for that build.
- More samples (other classes, an EV) would strengthen this; the capture keeps checking each packet's plausibility.

[HYPOTHESIS — pending confirmation]

- The telemetry PI equals the PI shown on the in-game upgrade screen for the build as installed. Hugo is checking this.

## 2. What telemetry gives us, exactly

| Value | Exact from telemetry? | How |
|---|---|---|
| PI and class of the build | Yes | `CarPerformanceIndex`, `CarClass` |
| Drivetrain after swaps | Yes | `DrivetrainType` |
| Car identity | Yes, once the mapping is verified | `CarOrdinal` |
| Cylinder count (detects engine swaps) | Yes | `NumCylinders` |
| Peak power / torque and their rpm | Measured, needs a full-throttle pull through the rev range | max of `Power`/`Torque` over `CurrentEngineRpm` |
| Redline | Yes | `EngineMaxRpm` |
| Top speed, 0–60, 0–100, braking | Measured by driving (depends on tune, surface and driver); not the game's stats-screen value | timed runs |
| **Which parts are installed** | **No** | must come from FH6 Ultimate (the user enters the build there, then applies it in game) |
| Weight, ratings, front % | No | in-game screen entry, or save import (§4) |

## 3. Capture workflow (proposed)

1. In FH6 Ultimate, the user opens a build (car + parts) and presses **"Measure in game"**. The app starts listening on
   127.0.0.1:<port> and shows the settings to use in the game.
2. In FH6 the user installs exactly those parts and starts driving.
3. The capture module reads packets and checks them against the expected build: `CarOrdinal` must match the car,
   `DrivetrainType` and `NumCylinders` must match the build's conversions. A mismatch is reported and nothing is stored.
4. It stores `CarPerformanceIndex`, `CarClass`, `DrivetrainType`, `EngineMaxRpm` as **measured** observations linked to
   the build, with timestamp, game build/version if known, packet count, and a hash of the build's part list.
5. Optional: a guided full-throttle pull records peak power/torque and rpm as measured values.
6. The user can also type values from the in-game upgrade screen (weight, ratings, PI) as `measured · manual entry`.

Key rule: **the part list is the user's declaration; the PI is measured.** The app shows both, and the observation is only
valid for that exact part list (any change to the build invalidates it).

## 4. Save import — a second exact source [HYPOTHESIS, needs investigation]

milleni's site states it reads the user's own FH6 Steam save (`C_ProfileData`) locally and shows each owned car "with the
game's own class, PI, power and weight for it as built", and marks the parts bought for it. If that holds, a save import
would give **parts + exact PI + weight** for every car in Hugo's garage at once, without driving. The save format is not
publicly documented here; reading it means writing our own parser for Hugo's own file. Listed as an optional phase that
needs Hugo's decision.

## 5. How measured data is used

- Display: a measured value always wins over an estimate and is labelled **MEASURED** (with date and method). Estimates are
  labelled **ESTIMATED ±x**. Nothing is ever unlabelled.
- Calibration: measured builds are the validation set for the PI estimator. The estimator's reported error (MAE, p90,
  n) is computed only from measured builds.
- Optimizer: results can be filtered to "measured only". Any optimizer result whose PI is estimated carries the label and
  a **"measure in game"** action, so a candidate build can be confirmed exactly before it is used.
- An honest consequence: the optimizer can only claim an exact PI for builds that were measured. For unmeasured candidates
  near the PI limit, the app recommends measuring the top few before trusting them.

## 6. Sources

- Official FH6 Data Out article: https://support.forza.net/hc/en-us/articles/51744149102611-Forza-Horizon-6-Data-Out-Documentation
- Official PI explanation (FH3/FH2 era, not confirmed for FH6): https://support.forza.net/hc/en-us/articles/360005372033-FH3-Performance-Index-and-Classes
- Community FH6 telemetry projects (not reviewed in detail, listed for reference only): github.com/Yotshiba/FH6_TELEMETRY,
  github.com/Jacobobber/fh6-tuner, github.com/sahmedhusain/forza-telemetry-out
