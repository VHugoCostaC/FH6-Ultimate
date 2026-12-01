# 02 — Data model, rules, PI, and what is missing

Builds on [01-reconnaissance.md](01-reconnaissance.md). Same legend: **[VERIFIED]**, **[HYPOTHESIS]**, **[GAP]**.

## 1. Vehicle properties

| Property | Unit | ForzaLabs field | milleni field | Status |
|---|---|---|---|---|
| Stock PI | 100–999 | `defaultRating` | `pi` | VERIFIED both |
| Class | D…X | derived | `cls` | VERIFIED (milleni from game class table) |
| Quick-upgrade max PI / class | PI | — | `maxPi`, `maxCls` | VERIFIED (milleni; excludes swaps/aero) |
| Drivetrain | AWD/RWD/FWD | `defaultDrivetrain` | `drive`, `driveSwaps` | VERIFIED |
| Engine placement | Front/Mid/Rear | — | `placement` | VERIFIED |
| Power / torque | hp, lb-ft (also kW, N·m) | `defaultPower/Torque` | `hp,kw,nm,lbft` + rpm | VERIFIED |
| Torque curve | rpm → N·m, kW | — | `detail.curve` | VERIFIED |
| Weight / front % | lb, kg, % | `defaultWeight`, `defaultFrontDisplacement` | `kg, lb, frontPct` | VERIFIED |
| Displacement, cylinders, aspiration | L | `defaultEngineDisplacement` | `displacementL, cylinders, aspiration` | VERIFIED |
| Gears | count | — | `gears` | VERIFIED |
| Tyre sizes | e.g. 245/40 R19 | — | `tires` | VERIFIED |
| 6 ratings (0–10) | — | `defaultSpeed…Offroad` | `ratings` | VERIFIED |
| Top speed, 0–60, 0–100, braking 60/100, lateral g 60/120 | mph, s, ft, g | yes | yes (+ metric, quarter mile) | VERIFIED; milleni flags several as converted estimates |
| Mech/aero balance, aero efficiency | 0–1 | yes | — | VERIFIED (labs only; meaning undocumented) |
| Price, rarity, source/unlock | CR | yes | yes | VERIFIED |

## 2. Upgrade categories [VERIFIED — identical structure on both sites]

| Area | Slots |
|---|---|
| Body kits & conversions | Engine Swap, Motor and Battery Swap, Drivetrain Swap, Aspiration, Body Kit (widebody) |
| Engine | Intake, Intake Manifold/Throttle Body, Fuel System, Carburetor, Ignition, Exhaust, Camshaft (Rotors/Compression on rotaries), Valves, Displacement, Pistons/Compression, Single Turbo, Twin Turbo, (Quad Turbo in code), Positive-Displacement Supercharger, Centrifugal Supercharger, Intercooler, Oil/Cooling, Flywheel, Restrictor Plate |
| Motor and battery (EV) | Motor and Battery |
| Platform & handling | Brakes, Spring and Dampers (Street/Sport/Race/Rally/Drift), Front/Rear Anti-roll Bars, Chassis Reinforcement/Roll Cage, Weight Reduction |
| Drivetrain | Clutch, Transmission, Driveline, Differential (Street/Sport/Race/Rally/Drift) |
| Tires & rims | Tire Compound (Street, Sport, Semi-Slick, 'Horizon' Semi-Slick, Slick, Rally, Offroad, Snow, Drift, Drag, Vintage …), Front/Rear Tire Width, Front/Rear Rim Size, Front/Rear Track Width, Front/Rear Tire Profile, Rim Style |
| Aero & appearance | Front Bumper, Rear Bumper, Rear Wing, Side Skirts, Hood (often manufacturer-branded, e.g. Nismo, Varis) |

Grades: Stock, Street, Sport, Race, plus Rally/Drift/Offroad variants (`level` 0–n in milleni data).

## 3. Compatibility rules

| Rule | Status | Evidence |
|---|---|---|
| Each car has its own list of slots and options; options are not global. | VERIFIED | milleni `detail.upgrades` per car; labs `vehicles[].parts` per car. |
| One option per slot; stock is an option. | VERIFIED | milleni editor uses one radio group per slot. |
| An engine swap replaces the whole engine slot set with the donor engine's own set. | VERIFIED | milleni `engineOptions[].parts`; labs `engines[].parts` + "include parts unlocked by engine swaps". |
| An aspiration conversion adds forced-induction slots (turbo/SC + intercooler) and removes the manifold slot. | VERIFIED | milleni editor: "Twin Turbo adds Twin Turbo, Intercooler". |
| Body kits / drivetrain swaps change the slot set and mass. | VERIFIED | `bodyOptions[].parts`, drivetrain swap `massKg`. |
| Some slots offer only the stock option ("No other option for Driveline"). | VERIFIED | milleni editor. |
| Mutual exclusions beyond the slot model (e.g. specific aero + specific body kit). | GAP | Not observed; must be derived from the per-conversion sub-trees or left unknown. |

## 4. PI and performance calculations

What is known:

1. **Stock PI, class thresholds, stock ratings and stock stats** are game data. [VERIFIED, two independent sources agree on structure; values to be cross-checked]
2. **Exact build effects** (per milleni's validation): power, torque and their rpm (from the curve × `Torque gain` %), redline,
   front-weight %, and mass (sum of `massKg`; ±0.3 %). [VERIFIED as the site's validated claim; we must re-validate]
3. **PI of an upgraded build is not stored in any accessible data.** [VERIFIED]
4. milleni estimates it with a lap-simulation model fitted to ~30 known builds (typical ±1 PI, 10 % of builds off by >7 PI). [VERIFIED claim]
5. ForzaLabs states its build data is collected per car. Per-part PI numbers sit behind sign-in/premium. [GAP]

6. The official Forza support article on PI (written for FH3/FH2; not confirmed for FH6) says PI ranks a car by its best
   lap time on a mathematically generated test track, and class boundaries are set from that data. [VERIFIED as the
   article's wording; HYPOTHESIS that FH6 works the same]
   https://support.forza.net/hc/en-us/articles/360005372033-FH3-Performance-Index-and-Classes
7. Other public FH6 sites checked on 2026-11-30 (fh6meta.com, forzahorizonhub.com, forza.net/fh6engines,
   calculators.games, apextunehub.com) give no per-part PI and no build-with-parts PI data. [VERIFIED]

Consequences for FH6 Ultimate:

- We **cannot** claim an exact PI for an arbitrary build. Any PI we compute is an *estimate* and must be labelled with its
  method and measured error.
- The only way to get exact PI per build is **ground truth observed in the game** (the user's own garage via save import,
  or manual entry from the in-game upgrade screen).
- An optimizer that ranks builds by estimated PI must expose the uncertainty: a build at "estimated 699" may be 701 in game.
  A configurable safety margin is required.
- Tuning (springs, gearing, ARB, damping, aero, diff) is **not** modelled by either public source. Common community
  formulas exist [HYPOTHESIS — unverified against FH6] and must be presented as heuristics, not results.

## 5. Missing or inaccessible information [GAP]

| Item | Why missing | Mitigation |
|---|---|---|
| ForzaLabs build DB (335,806 builds with PI and stats) | Viewable with Hugo's login, but the part list of each build sits under `/*/builds/`, which robots.txt disallows, and the ToS claims ownership | Not imported. Usable only for manual spot-checks by Hugo. Our ground truth comes from Hugo's own game. |
| ForzaLabs tuning calculator, build comparison, championship advisor | Not yet inspected (signed-in session now available) | Inspect for observable behaviour only. |
| Per-part PI deltas | Not stored in game data exports seen; labs gated | Estimation model + in-game ground-truth collection. |
| Upgraded-build acceleration/braking/grip | Not stored by the game for upgraded cars (per milleni) | Simulation estimates, labelled "not validated". |
| Interactions between parts on PI | Not observable without ground truth | Never assume additivity; test it. |
| Tune effects on performance | Not modelled anywhere public | Tuning calculator stays advisory. |
| 16 labs cars without stats, ~40 milleni cars without 0–100/100–0 | Source gaps | Keep null; show "unknown". Never fill. |
| Game-file parsing (`gamedbRC.slt`) | Requires owning the game and a local extractor | Possible later phase, local only, if Hugo wants it. |

## 6. Legal and provenance notes

| Source | Terms observed | Implication |
|---|---|---|
| ForzaLabs | ToS: *"The Service and its original content, features and functionality are and will remain the exclusive property of ForzaLabs and its licensors."* robots.txt disallows `/api/`. | Do **not** import ForzaLabs datasets into this project. Use it only as a behavioural reference and, at most, for manual spot-checks. |
| milleni | No licence or terms; explicit "Download the raw data (JSON)" link; fan-made disclaimer; data derived from game files. | Downloading the offered JSON for **local, personal** use is the intended use of that link. No licence is granted, so the raw file must **not** be committed to the repo or redistributed. It is fetched by a script on Hugo's machine into a git-ignored folder, with source URL, date and checksum recorded. |
| Game data (Microsoft / Playground Games) | Underlying IP of names, stats, images | Personal, non-commercial, local tool. Do not bundle images or logos. Hugo should review Microsoft's Game Content Usage Rules before any public release. [HYPOTHESIS that those rules apply; not reviewed here] |

This section is an engineering risk note, not legal advice.
