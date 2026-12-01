# 01 — Reconnaissance of the reference sites

Inspection date: **2026-11-30**. Method: a real browser session (Claude desktop app browser pane), reading rendered pages, the
DOM, hydration props, and the network requests the pages make on their own. No sign-in was performed, no access
restriction was bypassed, `/api/` paths disallowed by robots.txt were not called, and no proprietary source code was copied
into this repository. Where a site's own JavaScript was read, only its **public header comments and function names** were
used to understand *what* it does; nothing here reproduces *how* it does it.

Legend used throughout the docs:

- **[VERIFIED]** observed directly in a page, a payload, or the site's own documentation on this date.
- **[HYPOTHESIS]** an inference that has not been confirmed and must not be treated as fact.
- **[GAP]** information that exists but could not be accessed, or does not exist in any accessible source.

---

## 1. forza.labsgg.com ("ForzaLabs")

### 1.1 Architecture [VERIFIED]

| Aspect | Observation |
|---|---|
| Framework | Astro (server-rendered pages, `/_astro/*.js` bundles, `<astro-island>` hydration with React-style components). |
| Hosting | Netlify (serverless functions under `/.netlify/functions/*`). |
| Data delivery | Two patterns: (a) full dataset serialised into an island's `props` attribute at render time; (b) JSON from Netlify functions. |
| Auth | Account system (email/password, Google, Apple, X). Many tools redirect to `/shared/signin`. A "Premium" tier exists. |
| robots.txt | `Allow: /`, `Disallow: /api/`, `/shared/`, `/builds/`, `/*/builds/`. |
| Locales | en, es-MX, es, de, pt-BR, it, pl, fr, ja, ko. |
| Analytics | Google Analytics + FirstPromoter, opt-in via a cookie banner (declined during this session). |

### 1.2 Access map [VERIFIED]

Public (rendered without an account):

| Path | Content |
|---|---|
| `/cars` | Car list explorer, 673 vehicles. Filters: Manufacturer, Class, Year, Drivetrain; sort (Name A–Z, …); paginated 30 at a time. |
| `/cars/<year-make-model>` | Car detail: rarity, class/PI, drivetrain, price, simulation results, 0–10 ratings, technical specs, Car Mastery tree, community ratings, "more from make". |
| `/browse-cars`, `/manufacturers`, `/best`, `/drivetrain`, `/top-lists` | Server-rendered rankings/lists (no island data). |
| `/car-compare`, `/car-comparison`, `/collector-tool` | Islands carrying the same ~650 KB car dataset as `/cars`. |
| `/upgrade-guide` | Descriptive guide of every upgrade category and part (text baked into JS, no numbers). |
| `/forza-horizon-6/upgrade-search` | "Which cars can fit X" search. Data from `/.netlify/functions/fh6-upgrade-search`. |
| `/rare-upgrades` | Server-rendered list of cars with rare parts (motor/battery swap, roo bars …). |
| `/forza-horizon-6/most-expensive-builds` | Top-20 build ranking (car, total cost, PI, drive, number of upgrades). |
| `/tire-rim-viewer` | Rim viewer island (~260 KB props). |
| `/tuning/guide` | Tuning guide (text). |

Behind sign-in (redirect to `/shared/signin`, **not inspected**):

| Path | Expected content (from link labels only) |
|---|---|
| `/forza-horizon-6/vehicle-upgrades/all-upgrades` | Full upgrade database — **the page named in the mission.** |
| `/forza-horizon-6/vehicle-upgrades/cars/<slug>` | Per-car upgrades & builds. |
| `/forza-horizon-6/vehicle-upgrades/browse-builds` | Build database. |
| `/forza-horizon-6/tuning/calculator`, `/tuning/calculator` | Tuning calculator. |
| `/build-comparison-tool`, `/championship-build-advisor` | Build comparison / advisor. |
| `/forza-horizon-6/tuning/advanced-guide`, `/forza-horizon-6/tuning/telemetry` | Advanced tuning, live telemetry. |
| `/all-cars`, `/forza-horizon-6/car-masteries` | Alternative car list, mastery finder. |

"Open upgrade menu" buttons on the upgrade search are labelled **(Premium)**, so part of the gated area is paid, not just
login-gated. [VERIFIED for those buttons; HYPOTHESIS for the other gated pages.]

### 1.3 Data sources and endpoints [VERIFIED]

**A. Car dataset in hydration props** (`/cars`, `Carsbrowser` island). 673 records, fields:

```
id, manufacturer, manufacturerIndex(null), manufacturerVehicleIndex(null), carName, fullCarName, year,
carType, rarity, unlockCategory, howToUnlock, defaultDrivetrain, price,
defaultPower, defaultTorque, defaultWeight, defaultFrontDisplacement, defaultEngineDisplacement,
defaultRating (= PI), defaultSpeed, defaultHandling, defaultAcceleration, defaultLaunch, defaultBraking, defaultOffroad,
brake60, brake100, accel60, accel100, topSpeed, lateral60, lateral120, mechBalance, aeroBalance, aeroEfficiency,
createdAt, updatedAt (epoch ms as strings)
```

Units confirmed on the car page: power **hp**, torque **lb-ft**, weight **lb**, front weight **%** (`defaultFrontDisplacement`
is the front weight percentage despite its name), displacement **L**, speeds **mph**, braking distance **ft**.

Coverage: 16 cars have no stats at all (null drivetrain/PI/ratings); `brake100`/`accel100` missing on ~55; `howToUnlock`
missing on 494. `rarity` mixes rarity tiers with Forza Edition boost types (14 distinct values). 37 car types, 93 makes,
13 unlock categories.

**B. `GET /.netlify/functions/fh6-upgrade-search`** (called by the public upgrade search page, ~45 KB gzipped). Shape:

```
{ version, generatedAt,
  slots:   [{code, name, category}]               // 49 slots, categories: platform, tires, body, electric, engine, aspiration, drivetrain
  parts:   [[slotIndex, partName]]                // 904 part names
  engines: [{name, parts:[partIndex]}]            // 124 engines and the parts each one unlocks
  vehicles:[{id, name, make, type, year, price, drivetrain, dlc, rare,
             parts:[partIndex], engines:[engineIndex], drivetrainSwaps:[string]}]   // 645 vehicles
}
```

This is **compatibility only** (which part names a car can fit). It carries **no price, weight, PI or stat effect per part.**

**C. Other functions seen**: `POST fh6-vehicle-upgrade-availability` (car page CTA; body not observable), `ratings`,
`ratings/stats`, `ratings/user` (community star ratings).

### 1.4 Calculation logic [VERIFIED / HYPOTHESIS]

- The "Most expensive builds" page states the rankings *"only include cars we've finished collecting build data for"*.
  [VERIFIED] → ForzaLabs' build/upgrade numbers are **collected per car**, not derived from a published formula.
  [HYPOTHESIS] Their gated upgrade database is a catalogue of in-game observations (PI and stats after each part).
- No PI formula, PI delta table, or tuning formula is exposed on any public page. [GAP]

### 1.4b Signed-in area (inspected 2026-11-30 with Hugo's own logged-in session) [VERIFIED]

- `/forza-horizon-6/vehicle-upgrades/all-upgrades` is titled *"All Forza Horizon 6 Builds — Complete database of
  335806 upgrade combinations"*, with the note that more cars and combinations *"are actively being collected"*.
  It is a list of **builds**, not of parts.
- Each build row has: vehicle, class badge, **PI** (shown in card view, e.g. D 400, C 500, D 397), drive, make, type,
  tyre compound, total cost (CR), six ratings, power, torque, weight, power-to-weight, displacement, front %, mech/aero
  balance, aero efficiency, **number of upgrades installed**, 0–60, 0–100, top speed, 60–0, 100–0, lateral g at 60/120,
  DLC and rare flags. Filters: class (R…D), drivetrain, car type (38), tyre compound, manufacturer, country, advanced
  filters; column groups Basic / Limitations / Performance / Technical / Simulation; imperial/metric; table/cards; 100 rows
  per "Load more".
- **Which parts each build contains is not in the list.** It is on `/forza-horizon-6/builds/<id>`, a path disallowed by
  robots.txt (`/*/builds/`). That page was **not** opened.
- `/forza-horizon-6/vehicle-upgrades/cars/<slug>` is a per-car "upgrade explorer": engine swap, aspiration and drivetrain
  selectors, then the installable part **names** per slot (no price, no PI or stat effect per part), followed by the same
  build table filtered to that car (e.g. 846 builds for the 1932 Ford De Luxe Five-Window Coupe).
- **HAR capture provided by Hugo (not committed; it contains session tokens).** The build list is served by
  `POST /.netlify/functions/fh6_vehicle_list_upgrades` with `{limit, offset, filters{minRating, maxRating, minSpeed, …},
  sort}` and returns `{total, totalAll, builds[]}`. Each build has `id, buildKey (sha1), vehicleId, vehicleName, rating
  (= PI), drivetrain, cost, six ratings, powerHp, torqueFtlb, weightLb, frontDisplacementPct, engineDisplacementCc, mech/aero
  balance, aero efficiency, brake/accel/top speed/lateral g, upgradeCount, tireCompound, sourceImageDirectory, updatedAt`.
  **No list of installed parts.** Lookups (manufacturers, countries) go through a GraphQL-style `fh6_vehicle_upgrades`
  function. Many builds sit exactly on class caps (400, 500, 800) and `sourceImageDirectory` looks like
  `1_0_1_2_3_800`. [HYPOTHESIS] The builds are a systematic sweep of configuration × tyre × class cap (possibly the
  game's own auto-upgrade), captured from the game; this is not confirmed.
- No per-part PI delta was found anywhere in the signed-in area.
- [HYPOTHESIS] The build PI and stats are values recorded from the game ("collected"), which would make them ground truth.
  The site does not say how they were collected, so this is not confirmed.

### 1.5 Interactive features [VERIFIED]

Car list filters (manufacturer, class, year, drivetrain) and sort; upgrade search with free text, category chips with car
counts (Body & Aero 535, Engine Swaps 596, Drivetrain Swaps 629, Turbo & Supercharger 565, Engine Parts 578, Electric 8,
Drivetrain Parts 629, Platform & Handling 641, Tires & Rims 645), manufacturer and car-type filters, six sort orders, an
"include parts unlocked by engine swaps" toggle, and popular-search shortcuts; car compare; collector checklist; random car
wheel; interactive map; community ratings.

---

## 2. forza6-db.milleni.me ("Forza Horizon 6 Car Database")

### 2.1 Architecture [VERIFIED]

| Aspect | Observation |
|---|---|
| Framework | None. Vanilla ES2020 static site (`app.js`, `tuner.js`, `perf.js`, `garage.js`, `store.js`, `garage-ui.js`). |
| Routing | Hash routes: `#/` list, `#/car/<id>` detail, `#/tune/<id>` build editor, `#/builds` saved builds & comparison, `#/garage` save import. |
| Data | `data/cars.js` (list, ~1.5 MB), `data/detail/<id>.js` (per-car upgrade tree, loaded on demand), `data/perf-shared.js` (~3 MB physics data), `data/perf-model.js` (fitted coefficients), `data/perf-accuracy.js` (validation statistics). |
| Raw download | **`data/fh6_cars.json` (~52 MB) is offered as an explicit "Raw data" download link** in the header and footer. |
| Storage | Builds are saved in the browser (localStorage-style `store.js`); share links and export exist. |
| Network | No API; `fetch` from page scripts is blocked (strict CSP); everything is static files. |
| robots.txt / licence | No licence file or terms page found. Footer: *fan-made reference, not affiliated with Microsoft/Xbox/Playground; names, images, logos belong to their owners.* |

### 2.2 Provenance claimed by the site [VERIFIED — the site's own statement]

Footer: 675 cars *"from the Forza Horizon 6 game database (media/Stripped/gamedbRC.slt), generated 2026-11-02. Values are the
game's own stock figures, except braking, 0-60, 0-100 and the quarter mile, converted from the game data to the game's
current stats screen (estimates), and lateral g on a few cars (the simulation's)."*

### 2.3 Raw JSON structure [VERIFIED]

```
meta:    { generated, carCount: 675, source, maxPiBasis: "Quick Upgrade ceiling; swaps and aero can go higher" }
classes: [{ id, name, maxPi, maxIndex, color }]   // 8 classes
cars:    [675 × car]
```

Class table (from the game data, per the site):

| Class | Max PI | maxIndex (normalised 0–1) |
|---|---|---|
| D | 400 | 0.2874 |
| C | 500 | 0.4003 |
| B | 600 | 0.5069 |
| A | 700 | 0.6058 |
| S1 | 800 | 0.7012 |
| S2 | 900 | 0.7931 |
| R | 998 | 0.8862 |
| X | 999 | 1.0 |

Note: FH6 has an **R class (901–998)** and D tops out at 400. These differ from FH5 and from naive assumptions.

Car record (61 keys): identity (`id, name, year, make, model, country, region, type, typeGroup, rarity, source, sourceDetail,
added, addedDate, flags{unobtainable, autoshow, wheelspin, dlc, barnFind, treasure, reward}`), class (`cls, pi, maxPi, maxCls`),
`price`, drivetrain (`drive, driveSwaps, placement, gears`), engine (`engine, engineInfo{name, gameName, family, layout, cyl,
asp, dispL, diesel, from, fromId, hp, kw, nm, lbft}, swaps[…+price], aspiration, cylinders, displacementL, ev`), output
(`hp, kw, hpRpm, nm, lbft, nmRpm, redline`), mass (`kg, lb, frontPct, pwrKgPerHp`), performance (`topKph, topMph, t60, t100,
accelSource, qmTime, qmMph, b60m, b60ft, b100m, b100ft, lat60, lat120`), `ratings{speed, handling, accel, launch, braking,
offroad}`, `tires{front, rear}` (e.g. `245/40 R19`), images, and `detail`.

`detail` = `{ curve{rpm[], nm[], kw[], peak}, upgrades[], presets[], engineOptions[], drivetrainOptions[], bodyOptions[],
motorOptions[], aspirationOptions[] }`.

`detail.upgrades` = `[{ area, types:[{ type, part, category, options:[{ id, name, level, stock, price, massKg, mfr, attrs }] }] }]`.
79,306 options in total across all cars. Observed `attrs` keys: `Grade, Torque gain (e.g. "+3.9%"), Total mass (kg),
Displacement (cc), Max boost (bar), Front/Rear rotor (mm), Front/Rear pistons, Gears, Final drive, Compound, Width (mm),
Rim (in), Engine, Type, Aspiration, From, Power, Torque, Drive`.

**Conversions carry their own sub-tree**: each entry of `engineOptions` / `aspirationOptions` / `bodyOptions` has a `parts`
array listing the slots and options that exist *once that conversion is installed*. [VERIFIED on the 2019 370Z Nismo.]

Null coverage: `t100` 43, `b100*` 39, `aspiration`/`displacementL` 20 (EVs), `t60` 4, `b60*` 3, `maxPi`/`maxCls` 2.

There is **no PI delta per part** in the data. [VERIFIED]

### 2.4 Build editor (`#/tune/<id>`) [VERIFIED]

- Lists every upgradable slot (35 on the 370Z Nismo) grouped by area, each option with price and mass change.
- Conversions (engine, drivetrain, aspiration, body) change the slot set: e.g. choosing Twin Turbo "adds Twin Turbo,
  Intercooler" and removes Intake Manifold.
- Live summary: class & PI, PI change, "PI test lap" time, upgrade cost, weight, power, torque, power-to-weight, front
  weight, power/torque curve, six ratings, top speed, 0–60, 0–100, quarter mile, braking 60–0 / 100–0, lateral g at 60/120.
- Test performed: Race Intake + Race Weight Reduction on the 370Z Nismo → **A 603 → A 650 (+47 PI, labelled EST.)**,
  lap 1:50.7 → 1:46.6, weight 3,389 → 2,764 lb, power 350 → 364 hp.
- Every estimated figure is labelled with its typical error. The site's own accuracy statement (summarised):
  - **Exact** for any build: power, torque, their rpm, redline, front weight (checked against the game on 61 builds).
  - **Estimated**: PI (typical ±1, 1-in-10 beyond ±7.3; 30 reference builds), ratings (±0.1; 12 builds), weight (±0.3 %;
    143 builds), top speed (±1.4 %; 118 builds). 0–60, 0–100, braking, quarter mile and lateral g are **not validated** for
    upgraded builds.
  - Upgrade cost = sum of shop prices; the game's own parts value differs on most engine swaps.
  - **Tune settings are not modelled** (default tune only).
- Save, save as copy, share link, export, delete; `#/builds` lists saved builds and compares them.

### 2.5 PI model (from the public header of `perf/pi.js`) [VERIFIED that this is what the site describes; the model itself is the site's, not the game's]

The site estimates PI by simulating a reference lap: physics parameters of the build → a simulation (top speed, 0–60,
braking, lateral g) → a lap on a "PI.xml" track definition from the game files, using the game's `PhysicsSettings.ini`
rating maps and **coefficients fitted offline** against known in-game builds; the result is then **anchored** to the car's
stock in-game PI. Tyre-compound changes are handled with measured within-car pairs where available.

[HYPOTHESIS] The game's PI is a monotone function of a simulated lap time on a fixed reference course. This is the
site's working model, consistent with its ±1 PI typical error, but it is not a published game formula.

### 2.6 Other features [VERIFIED]

- List: search (name/make/model/engine), engine search (name/layout/aspiration/donor), filters for engine (stock or swap),
  drivetrain (stock or swap), make, category, origin, year, PI range, availability, rarity, "hide unobtainable"; 16 sort keys;
  table/grid views; unit toggle imperial/metric; per-row compare.
- Car detail: stats, ratings, torque/power curve with engine-swap overlays, engine swap table with donor car and price,
  upgrade tree (graph and list views) of every area → type → option.
- Garage import: reads the user's own FH6 Steam save (`C_ProfileData`) **locally in the browser** to show owned cars with
  the game's own PI/power/weight as built. Nothing is uploaded, per the page.

---

## 3. Cross-site comparison [VERIFIED unless marked]

| Topic | ForzaLabs | milleni |
|---|---|---|
| Car count | 673 (645 with upgrade data) | 675 |
| Data origin | Collected/observed (own statement) | Extracted from game files (own statement) |
| Upgrade data publicly | Compatibility names only | Full per-car options with price, mass, attributes |
| Per-part PI | Gated [GAP] | Not stored; estimated by a model |
| Tuning calculator | Gated [GAP] | Not present ("default tune") |
| Build optimizer | Gated advisor [GAP] | Not present |
| Licence/terms | ToS: content is exclusive property of ForzaLabs | No licence; fan-made, no terms |

IDs differ between the two sites (labs `id` 785–6301; milleni `id` is the per-car file id, e.g. 3307), and names are
formatted differently (ForzaLabs' list title-cases names such as "1957 Bmw Isetta 300", while its upgrade search uses
"BMW"; milleni uses "AMG Transport Dynamics" where ForzaLabs uses "AMG TD"). Matching by name alone is unsafe; Phase 1
needs an explicit, reviewed ID mapping table. A field-by-field comparison of stock PI and stats between the two sources
has **not** been done yet [GAP] and is the first validation task.
