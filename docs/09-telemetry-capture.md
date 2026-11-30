# 09 — Telemetry capture: exact PI from FH6 Data Out (Phase 4b)

Implements the workflow of [doc 05](05-measured-data-capture.md). Code: `src/fh6/telemetry/`, API
`src/fh6/api/telemetry.py`, UI in the Build calculator ("Measured in game").

## 1. Packet parser

- Field list, order and types: the official article (88 fields, `IsRaceOn` … `NormalizedAIBrakeDifference`), typed in
  `telemetry/packet.py`. Computed offsets: `CarOrdinal` 212, `CarClass` 216, `CarPerformanceIndex` 220, `Power` 260,
  `Torque` 264 (tested).
- The listed fields add up to **323 bytes**; the article states **324**. The parser needs only the 323 documented bytes and
  ignores anything after them.
- **Verified on real packets** (Hugo's PC, 2026-11-30, one sample): 324-byte packets, little-endian, fields at the
  documented offsets from byte 0. `CarOrdinal` 1090 matched our car 1090 (2009 Mercedes-Benz SL 65 AMG Black Series),
  so **CarOrdinal = car id**. Telemetry reported `CarPerformanceIndex` 800 with `CarClass` 4 (S1); **whether this equals the PI shown on the in-game
  upgrade screen is not yet confirmed** (pending Hugo's check).
  `DrivetrainType` 2 (AWD), `NumCylinders` 10 (a V10 swap) and `EngineMaxRpm` 10,000 were consistent with the build.
  This is one car; the checks below stay on so that a game update or an odd car is caught. Every capture runs
  plausibility checks on its first packet (size, `IsRaceOn` 0/1, PI 100-999, class 0-7 and consistent with the PI band,
  drivetrain 0-2, cylinders, rpm, fuel, gear). A failed check is shown in the UI and by `fh6 telemetry inspect`.

## 2. Confirming the format on Hugo's PC (one-off)

```powershell
uv run fh6 telemetry record --seconds 20     # in FH6: Data Out On, IP 127.0.0.1, port 5607; drive during the 20 s
```

It writes `data/telemetry/record_<time>.bin` and prints the checks, the car identity seen (`CarOrdinal`, class, PI,
drivetrain, cylinders) and the peak power/torque. Compare the PI with the upgrade screen. Also record a car whose id you
know from the Vehicles page, to confirm `CarOrdinal` = car id. `fh6 telemetry inspect <file>` re-checks a file later.

## 3. Capture workflow

1. Save the build in the Build calculator and install exactly those parts in game.
2. **Start capture** (port 5607 by default; ports 5200-5300 are refused because the game uses them). The server listens on
   127.0.0.1 only.
3. Drive. The panel shows packets received, the PI and class the game sends, and the checks:
   - **block** (must pass to save): packets received while driving; PI stable (the same car/PI in at least 60 driving
     packets and no other car/PI seen in the capture).
   - **confirm** (a mismatch must be confirmed by the user): `CarOrdinal` = the build's car id (verified on one car; still checked), drivetrain
     = the car's stock drivetrain when no drivetrain swap is chosen, cylinders = stock count when no engine swap is
     chosen.
4. **Stop and save**: stores a `telemetry_capture` row (identity, PI, packet counts and sizes, peaks, checks, confirmations)
   and the recorded packets (`data/telemetry/capture_NNNNN.bin`, up to 600 packets), and a **MEASURED** `pi` observation
   with method `telemetry`, tied to the build's parts fingerprint.
5. Optional: tick "I did a full-throttle pull to the redline" to also save the highest power (kW) and torque (N·m) seen
   as measured values. Only possible when full throttle was seen in the capture. These are instantaneous maxima over the
   pull and may differ slightly from the rounded upgrade-screen figures.

The calculator then shows the PI as **MEASURED in game (telemetry)**. Changing the build's parts makes it a different
fingerprint: the measurement stays recorded but is no longer used for the changed build.

## 4. API

| Endpoint | Purpose |
|---|---|
| `POST /api/captures` | `{build_id, port}`: start listening for that saved build (one capture at a time) |
| `GET /api/captures/current` | Live status: packets, identity, PI, peaks, checks, layout checks, `can_save`, `needs_confirmation` |
| `POST /api/captures/current/stop` | `{save, confirm: [check names], record_peaks}` |
| `GET /api/captures?build_id=` | Saved captures |

## 5. Still open

- Format, byte order and `CarOrdinal` = car id are verified on one car (§1). Confirming them on a few more builds
  (different classes, an EV) would make the evidence stronger.
- **Telemetry PI = upgrade-screen PI is not yet confirmed** [HYPOTHESIS]: compare the two on the same build.
- Weight, front %, and ratings are not in Data Out: they still need manual entry from the upgrade screen.
- A PI estimator, with its error measured on the captured builds, is the next step once enough builds are measured.
