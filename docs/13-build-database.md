# 13 — Build database ("All builds" page)

Date: 2026-12-01. Reason: Hugo compared our Upgrades page with ForzaLabs `/forza-horizon-6/vehicle-upgrades/all-upgrades`
("All builds", ~336k upgrade combinations) and found it looked nothing like it.

## What the reference page is (seen in Hugo's signed-in browser, 2026-12-01)

One big sortable table, **one row per build**. Filters: search, class, drivetrain, car type, tyre compound, manufacturer,
country, advanced filters. Column groups Basic / Limitations / Performance / Technical / Simulation; Imperial/Metric;
Table/Cards; "100 of N" with load more. Each row: compare and favourite controls, image, car name with View Build /
Upgrades links, class badge, drive, make, type, tyre, cost, six ratings, power, torque, weight, P/W, displacement,
front %, mech/aero balance, aero efficiency, upgrade count, 0-60, 0-100, top speed, 60-0, 100-0, G@60, G@120, DLC, rare.
Their numbers are collected from the game (doc 01 §1.4b); ours are not.

## Where our rows come from

| Source | How | Refreshed |
|---|---|---|
| `recommender` | `uv run fh6 builds generate`: for every car and every class cap at or above its stock PI, the build recommender (doc 10) with objective power-to-weight, aspiration and drivetrain conversions allowed, top 3 per cap and torque-gain rule. Distinct builds per car are stored once. | When the command runs (or "Regenerate" for one car). Each run is recorded in `build_db_run` with its parameters and optimizer version. |
| `saved` | The user's saved builds, through the same engine. | On every read of the list. |

Options: `--top`, `--vary`, `--classes`, `--cars`, `--node-limit` (per search; a car that hits it is counted as
incomplete and its builds are "best found", not proven best), `--jobs` (worker processes, default CPU count − 1).

## Columns: what is filled and what is not

| Group | Filled | Shown as missing (—), with the reason in the column tooltip |
|---|---|---|
| Basic | drive (stock, or the drivetrain named by a swap; never guessed when the name is ambiguous), make, type, tyre compound (when the car has that slot), cost | — |
| Limitations | upgrade count, engine/aspiration swaps, DLC | rare-part flag (not in our data) |
| Performance | — | all six ratings: not modelled for a modified build |
| Technical | power and torque (a range when the torque-gain rule is unverified), weight (≈ when weight reduction is estimated), P/W (from the lower end of a power range), displacement (stock engine only) | front %, mech/aero balance, aero efficiency |
| Simulation | — | 0-60, 0-100, top speed, braking, lateral g: not modelled |

PI is **measured** (read in game), **stock**, **≈ estimated** (doc 11) or unknown (engine swaps); the class filter
uses that PI. The stock values of the unmodelled figures stay on each car page.

## Interactions

Search (car or part name), class chips with counts, drivetrain / type / tyre / make / country, advanced (PI range,
max cost, PI status, source, favourites only), column-group toggles, metric/imperial, table/cards, sort on every
modelled column (unknowns last), 100 per page with "Load more", compare up to 4 builds (figures and part-by-part),
favourites kept in the browser. The same table appears filtered to one car on the car page ("Builds" tab).
