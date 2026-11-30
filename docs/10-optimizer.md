# 10 — Build optimizer (Phase 5)

Code: `src/fh6/optimize/` (pure search and request layer), API `src/fh6/api/optimize.py`, screen `web/src/Optimizer.tsx`.

## 1. What it optimises, and what it cannot

The optimizer can only rank builds on figures the engine computes (doc 08 §1):

| Figure | Status | Used as |
|---|---|---|
| Peak power | UNVERIFIED rule (stock × 'Torque gain') | objective, or a minimum |
| Weight | ESTIMATED (stock + mass changes) | objective, or a maximum |
| Cost | EXACT (shop prices) | budget, and tie-break |
| PI | **not computed** for a modified build (MEASURED or STOCK only) | limit, applied only where known |

Objectives: **Most power**, **Best power-to-weight**, **Least weight**. Ties are broken by lower cost, then lower weight.

Not modelled: grip, aero, handling, braking, the six ratings, top speed, acceleration. So:

- By default the optimizer chooses only the slots where some part changes torque (Most power), torque or weight
  (power-to-weight), or weight (Least weight). Every other slot keeps the starting build's choice (stock by default).
  The user can tick more slots; a ticked slot is chosen on power, weight and cost alone (e.g. tyres by weight, not grip).
- **PI is never estimated.** A result's PI is MEASURED (this exact build, by parts fingerprint, was read in game),
  STOCK, or "PI not confirmed". A PI limit or class excludes only builds whose PI is *known* to be over it. A result
  marked "PI not confirmed" may be over the limit in game. The screen says so above the results.
- How several torque gains combine is not verified, so a power objective is searched under both rules (added,
  multiplied) and both lists are returned; the screen shows one list when they are identical.
- Engine and motor swaps are not searched for power objectives (the source has no output for the swapped engine); they
  are listed as "not searched" with the reason. They are searched for Least weight.

## 2. Search (exhaustive, with proof)

Per conversion set (the starting build's conversions, or every combination of the kinds the user lets vary):

1. **Slot resolution** as in the calculator (doc 08 §2). Fixed slots take the starting build's part (stock if that part
   is not offered after the conversion). A slot with no stock option is always chosen by the optimizer.
2. **Dominance per slot**: an option worse or equal on gain, mass and cost than another option of the same slot is
   dropped. Identical options are kept once (first in source order) and reported as "same figures".
3. **Branch-and-bound** over the free slots, ordered by spread of gain, then mass, then cost. The figures are separable
   by slot and every objective is monotone in each (more gain never worse, more mass or cost never better), so the
   bound is the score of the best remaining gain, least remaining mass and least remaining cost.
   With a budget, a tighter bound comes from multiple-choice knapsack tables over the remaining slots (400 buckets,
   prices rounded **down**, so the bound stays optimistic and pruning stays exact).
4. A shared top-K (K = 10) across conversion sets, so a good build found in one set prunes the next.

**EXHAUSTIVE** means every candidate was evaluated or provably excluded. If the node limit (default 2,000,000) is hit,
the result is labelled **INCOMPLETE** ("best found, not proven best").

Result 1 is the optimum over every build. Results 2..K are the best builds that use no dominated part (a build with a
part that is worse on everything than another option of the same slot is never listed).

Tests (`tests/test_optimize.py`): branch-and-bound equals brute force on 40 random trees (all objectives, both rules,
budget, weight and power limits) for the optimum, and on the full top-K among efficient builds; 30 more random trees
with no dominated options and tight budgets test the knapsack bound. Request-layer tests check PI labelling, the PI
filter (measured over the limit → excluded; stock over the limit → excluded; unknown → kept and labelled), engine
swaps, fixed slots, required slots, and that every result's fingerprint and figures equal the calculator's.

## 3. Timings

Synthetic trees (this machine, Python 3.13, one rule): up to 30 free slots with 4 non-dominated levels each and a
budget, every case was exhaustive in under 2 s; most under 0.3 s. Without the knapsack bound the same budget cases hit
the 5,000,000-node limit, which is why it is there.

Real data is not in the repository. Timings per class on the real catalogue come from:

```powershell
uv run fh6 optimize bench                       # power-to-weight, aspiration/drivetrain/body may vary, no budget
uv run fh6 optimize bench --budget 100000       # the same with a budget
```

Each run writes `data/reports/optimizer_bench_<time>.md` (per class: cars, exhaustive, incomplete, not run, median and
max seconds, cars where the two torque rules disagree on the best build). **Not yet run on Hugo's data.**

Not built from the roadmap's Phase 5 list, because the measured times do not need them: background jobs,
multiprocessing, memoisation, a heuristic fallback. If the bench on real data shows slow cars, they come next.

## 4. API and screen

| Endpoint | Purpose |
|---|---|
| `GET /api/optimize/{car_id}/slots` | Every slot the car can have, which ones are modelled, the default free slots per objective, conversion kinds |
| `POST /api/optimize` | `{objective, start: spec, free_slots?, vary_conversions[], budget_cr?, max_mass_kg?, min_power_kw?, pi_limit?, top_k}` → runs (one per torque rule) with status, stats and results (spec, changes, figures, PI with status and `within_limit`), scope, and the user's measured builds of the car |

Screen **Optimizer** (`#/optimize?car=<id>&class=<code>`): pick a car, then a class (or a PI limit); the search runs by
itself and re-runs when the class or objective changes. Each result opens in the Build calculator with its parts
(`#/build?car=&spec=`), where it can be saved and measured. The calculator links back with "Optimize from this build".

## 5. Open

- A class list with only confirmed PI needs measured builds, or a PI estimator with a measured error (doc 03 §4.2),
  or the save import (doc 05 §4). Decision pending with Hugo (2026-11-30).
- Run the bench on the real data and record the timings here.
