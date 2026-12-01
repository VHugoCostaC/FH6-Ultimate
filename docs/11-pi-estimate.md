# 11 — PI estimate (uncalibrated)

Code: `src/fh6/engine/pi_estimate.py`, used by `engine/pi.py` (calculator) and `optimize/run.py` (class filter).

## 1. Why an estimate, and how good it can be

Hugo wants to pick a car and a class and get the best builds without measuring them in game (2026-11-30). The PI of
a modified build is not in any accessible data (doc 02 §4), the Xbox/Microsoft Store save is in protected storage and
is not read (and would only cover cars already built), and in-game measurement was declined. So the class filter uses
an estimate. It is **always labelled ESTIMATED** and never shown as exact.

Measured on the real data (675 cars, 2026-11-30, leave-one-out: each car predicted by a model fitted without it):

| What is predicted | From | Typical error (MAE) | 1 car in 10 worse than |
|---|---|---|---|
| Stock PI | ln power, ln mass, lateral g at 60/120 mph, AWD/FWD | **38 PI** | 81 PI |
| Stock PI, with a quadratic term | same + (ln p/w)², interactions | 35 PI | 72 PI |
| Quick-upgrade PI gain (`maxPi − pi`) | stock PI, ln p/w, lateral g | 28 PI | 59 PI |

The linear model is used (the quadratic one is barely better and is not guaranteed monotone, which the optimizer's
bounds need).

## 2. Model

    PI ≈ a + b·ln(power) + c·ln(mass) + d·lat_g_60 + e·lat_g_120 + f·AWD + g·FWD      (fitted on stock cars)
    PI_build ≈ PI_stock + b·ln(power_build / power_stock) + c·ln(mass_build / mass_stock)

On the 2026-11-30 data, b = 212 and c = −152: +20 % power ≈ +39 PI, −5 % weight ≈ +8 PI. The model is refitted from the
database for each import (pure Python least squares, cached per import run) and switched off if b ≤ 0 or c ≥ 0.

What the shown range covers: both torque-gain rules (doc 08 §1) and the 90 % uncertainty of b and c. It does **not**
cover the model being wrong for modified builds, which has not been measured; the UI shows the typical cross-car error
(±38) next to every estimate for that reason.

Not in the model: tyres, suspension, anti-roll bars, brakes, aero, gearing, drivetrain and body conversions. A build
that changes them gets an estimate that ignores them, and the list of ignored parts is shown with it. No estimate after
an engine or motor swap (no output data); those builds stay UNKNOWN.

## 3. In the optimizer

- PI order: MEASURED > STOCK > ESTIMATED > UNKNOWN. A measured PI always replaces the estimate.
- With a class or PI limit, a build is kept when its PI is at or under the limit, using the conservative (higher) of the
  two torque rules for the estimate. Branch-and-bound prunes on the estimate with exact bounds (the estimate rises with
  gain and falls with mass), tested equal to brute force on 30 random trees.
- Under a PI limit, per-slot dominance is restricted to options with the same gain and mass (less gain or more mass can
  be what keeps a build under the limit).
- Each result has `limit_status`: `confirmed_in` / `confirmed_over` (measured or stock), `estimated_in` (estimated at
  least one typical error under the limit), `near_limit` (estimated within the typical error of the limit: uncertain).
  The best builds of a class are usually `near_limit`, because the search fills the class up to its limit.
- Default free slots for power-to-weight are now the torque-gain slots plus Weight Reduction only (brakes and wheels
  change weight but mostly grip, which the estimate does not include). The base-tree slots of the area "Body Kits and
  Conversions" (the source repeats the swaps there as parts) are never freed; conversions are searched as conversions.
- Real data, all 675 cars, class limit = next class up, stock start: every search EXHAUSTIVE; power-to-weight median
  0.01 s, p95 0.6 s, max 3.7 s; max power with a 100,000 CR budget max 0.2 s.

## 4. Fix found on the way

The calculator treated a non-stock part in the base-tree "Engine Swap" / "Motor and Battery Swap" slots as if the
stock engine were kept. Those now count as swaps: output NOT_COMPUTED, no PI estimate.

## 5. Improving it

Any build whose PI is read in game (Data Out capture, doc 09, or typed in) becomes MEASURED at once. With about 20–30
measured modified builds the estimator's error on modified builds could be measured and the model refitted; Hugo
declined doing that on purpose (2026-11-30), so it is not planned.
