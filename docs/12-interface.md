# 12 — Interface: page structure modelled on ForzaLabs

Date: 2026-12-01. Reason: Hugo found the first UI (five flat tabs, large tables) looked nothing like the reference site.

## Method and limits

- The ForzaLabs public pages (`/cars`, a car page, `/upgrade-search`, `/upgrade-guide`, `/car-compare`) were read as text
  on 2026-12-01; the signed-in build database was described in [01-reconnaissance.md](01-reconnaissance.md) §1.4b.
  No screenshots were possible this time (browser extension and PC offline), so layout details are inferred from page
  text and structure. [VERIFIED for labels and section order; HYPOTHESIS for exact visual layout.]
- Only **structure, workflows and interactions** are reproduced. No logo, image, CSS, code, copy or data from ForzaLabs is
  used. Palette (dark + amber), the brand mark and the card visuals are our own.
- We have no car photos (none in the imported source). Car cards and the car hero draw a band from the car's class
  colour, its class letter and a drivetrain diagram instead.

## Gap list (reference → what we built)

| ForzaLabs | FH6 Ultimate |
|---|---|
| Grouped mega-menu (Browse Cars, Tools, Guides, Top Cars, Premium), breadcrumbs, footer columns | `Layout.tsx`: grouped menu (Browse Cars, Top Cars, Upgrades, Builds, Tools), quick car search, breadcrumbs, footer |
| Landing page with tools | `Home.tsx`: search hero, counters, tool cards, browse by class/type, highest-PI cars |
| Car list: count, filters Manufacturer/Class/Year/Drivetrain + sort, 30 per page | `Vehicles.tsx`: same filter bar + "More filters", class chips, removable filter chips, cards/table, metric/imperial, column groups (Basic/Performance/Technical/Ratings), "Show more" by 30 |
| Car page: hero (rarity, year, model, make, type, PI/class/drive/price), Simulation Results, Performance bars, Technical Specs, More from make | `CarDetail.tsx`: same order, then our extras: torque/power curve, tabs Upgrades / Engine swaps / All data & provenance |
| Browse by manufacturer / type | `Browse.tsx` `GroupIndex` |
| Top cars by class / drivetrain / overall, most expensive, worst | `Browse.tsx` `TopLists` (ranked by stored PI or price only; "lowest rated" = lowest stock PI) |
| All builds (`vehicle-upgrades/all-upgrades`) | `AllBuilds.tsx` at `#/upgrades`: build database table, see [13-build-database.md](13-build-database.md) |
| Upgrade search: free text, category chips with counts | `Upgrades.tsx` at `#/upgrades/parts`: search, category chips (areas, counted by distinct part names), slot filter, part → cars |
| Car comparison tool | `Browse.tsx` `Compare`: up to 4 cars, best value per row (missing values never win, ties have no winner) |
| Build database (cards/table) and build recommender (premium) | `Optimizer.tsx` "Build recommender": stepper, class chips, results as build cards or table |

## Honesty rules kept

- PI on modified builds is still labelled **estimated** (≈) or **measured**; "unknown" when it cannot be estimated.
- Source estimates keep the "≈ est." mark; derived values keep "derived".
- Missing values show "—"; sorts put them last; comparisons never pick them as best.

## Not done in this pass

- Tuning calculator (needs its own analysis first, per the development workflow).
- Guides, map, collection tracker and the other ForzaLabs extras that need data we do not have.
