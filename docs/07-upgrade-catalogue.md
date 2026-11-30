# 07 — Upgrade catalogue (Phase 3)

Every upgrade slot, option and conversion the source lists, per car, stored by `fh6 data import` and browsable in the app.

## What is stored (migration 0003)

| Table | Content |
|---|---|
| `conversion` | One row per entry of the five conversion lists (`engine`, `motor`, `drivetrain`, `aspiration`, `body`), in source order: name, level, stock flag, price, mass change, manufacturer |
| `upgrade_option` | One row per option. `conversion_id` NULL = the car's base tree (`detail.upgrades`); otherwise the option belongs to that conversion's sub-tree (`parts`), i.e. it exists only once the conversion is installed. Area, slot type (`type`), part key (`part`), category, order, source option id, name, level, stock flag, price, mass change, manufacturer |
| `upgrade_attr` | One row per attribute of an option or a conversion. `value_json` is the source value exactly. `num_value` is filled only for a plain number (unit taken from the key, e.g. `Total mass (kg)` → kg) or a signed percentage (`+3.9%` → 3.9, unit %) |

Source option ids are kept but not used as keys: the validator reports repeats, so rows have their own ids.

**Completeness check.** After loading, the import compares its counts of base options, conversion entries and sub-tree
options with the validator's counts from the same file. If any differ, the whole import is rolled back. The real file of
2026-11-02 has 79,306 options in the base trees (doc 01 §2.3); `pytest -m realdata` checks all three counts on the downloaded
file.

Not stored yet: `detail.presets` (99 cars have them; their meaning is not documented by the source) — to be looked at with
the build engine in Phase 4.

## What is not here

This is a catalogue, not a calculator. No effect of a part is computed in Phase 3: power, torque, weight and PI of a build
are the Phase 4 engine's job (with measured PI from Phase 4b). Attributes such as `Torque gain` are shown as the source
states them.

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/cars/{id}/upgrades` | The car's base tree (areas → slots → options with attributes) and its conversions, each with its sub-tree, in source order, plus counts |
| `GET /api/parts/slots` | Every slot type with the number of cars, distinct option names and options; overall totals |
| `GET /api/parts/names?slot=&q=` | Distinct option names (filter by slot and by words in the name or manufacturer), with the number of cars, how many offers are on the stock car vs after a conversion, and the price range |
| `GET /api/parts/cars?slot=&name=` | "Which cars fit this part": every car offering it, and for each offer whether it is on the stock car or only after a named conversion, with price and mass change |
| `GET /api/engine-swaps?q=` | Engines offered as swaps (from each car's `swaps` list), grouped by engine name, with donor car, number of cars and the ranges of power, torque and price |
| `GET /api/engine-swaps/cars?name=&game_name=` | Cars that can take that engine, with the swap's output and price for each car |

## Screens

- **Car page → Upgrade catalogue**: conversions by kind (each opens its sub-tree), then the stock car's upgrades by area
  and slot, with price, weight change, manufacturer and attributes.
- **Upgrades → Parts**: pick a slot and/or search a name; the list shows how many cars offer each part; picking one lists
  those cars, marking offers that need a conversion first. State lives in the URL.
- **Upgrades → Engine swaps**: searchable list of swap engines; picking one lists the cars that accept it.
