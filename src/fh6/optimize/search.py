"""Branch-and-bound over the free slots of one conversion set. Pure: no database, no engine model.

The modelled figures of a build are separable by slot (doc 10 §2):
  gain  = the parts' 'Torque gain' percentages, combined by the chosen rule (added, or multiplied)
  mass  = stock mass + the sum of mass changes
  cost  = the sum of shop prices
Every objective and constraint is monotone in each of them (more gain is never worse, more mass or cost is never
better), so an optimistic bound for a partial build is the score of (best remaining gain, least remaining mass, least
remaining cost) taken slot by slot. Pruning on that bound never drops a build that could be in the result, so a search
that finishes within its node limit has evaluated or provably excluded every candidate: EXHAUSTIVE. If the limit is hit,
the result is what was found so far and is labelled INCOMPLETE.

Results are the top K *efficient* builds: builds in which no part is dominated, i.e. worse or equal on gain, mass and
cost than another option of the same slot (exact ties are kept once, the first in source order, and the others are
reported as equivalent). The first result is the optimum over every build; the next ones are the best alternatives that
do not use a pointless part.
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

ADDITIVE, MULTIPLICATIVE = "additive", "multiplicative"
RULES = (ADDITIVE, MULTIPLICATIVE)

Score = tuple[float, ...]


@dataclass(frozen=True)
class Item:
    """One option of a free slot, reduced to what the search needs."""

    key: int  # option id
    gain: float  # 'Torque gain' in percent (0 if none)
    mass: float  # mass change in kg (0 if none)
    cost: float  # price in CR (0 for the stock option or when the source has no price)


@dataclass(frozen=True)
class Totals:
    gain_sum: float  # sum of percentages
    gain_prod: float  # product of (1 + g/100)
    mass: float  # absolute build mass (stock + changes)
    cost: float

    def factor(self, rule: str) -> float:
        return 1 + self.gain_sum / 100 if rule == ADDITIVE else self.gain_prod


@dataclass(frozen=True)
class Limits:
    budget_cr: float | None = None
    max_mass_kg: float | None = None
    min_factor: float | None = None  # min power / stock power, under the rule being searched
    pi: PiCap | None = None  # prune on the ESTIMATED PI (only set when no build of the car has a measured PI)


@dataclass(frozen=True)
class PiCap:
    """Estimated PI = stock_pi + b_power·ln(F) + b_mass·ln(mass / stock_mass), F the larger of the two rules' factors
    (the conservative one). b_power > 0 and b_mass < 0, so it rises with gain and falls with mass."""

    stock_pi: float
    b_power: float
    b_mass: float
    stock_mass: float
    limit: float

    def estimate(self, factor: float, mass: float) -> float:
        if factor <= 0 or mass <= 0:
            return math.inf
        return (
            self.stock_pi + self.b_power * math.log(factor) + self.b_mass * math.log(mass / self.stock_mass)
        )

    def factor_cap(self, mass: float) -> float:
        """Largest factor whose estimate stays within the limit at this mass."""
        if mass <= 0:
            return math.inf
        return math.exp(
            (self.limit - self.stock_pi - self.b_mass * math.log(mass / self.stock_mass)) / self.b_power
        )


@dataclass
class Found:
    score: Score
    choice: tuple[int, ...]  # option key per free slot, in the caller's slot order
    totals: Totals


@dataclass
class SearchStats:
    nodes: int = 0
    leaves: int = 0
    pruned_bound: int = 0
    pruned_limits: int = 0
    rejected: int = 0  # complete builds refused by the accept() callback (e.g. a measured PI over the limit)
    complete: bool = True


@dataclass
class Shared:
    """Top-K kept across several searches (one per conversion set), so a bound found in one prunes the next."""

    k: int
    node_limit: int
    heap: list[tuple[Score, int, Found, object]] = field(default_factory=list)  # min-heap on score
    stats: SearchStats = field(default_factory=SearchStats)
    _seq: itertools.count[int] = field(default_factory=itertools.count)

    def full(self) -> bool:
        return len(self.heap) >= self.k

    def worst(self) -> Score | None:
        return self.heap[0][0] if self.full() else None

    def offer(self, found: Found, tag: object) -> None:
        # The sequence number keeps the order stable among equal scores: the first found stays.
        entry = (found.score, -next(self._seq), found, tag)
        if not self.full():
            heapq.heappush(self.heap, entry)
        elif found.score > self.heap[0][0]:
            heapq.heapreplace(self.heap, entry)

    def results(self) -> list[tuple[Found, object]]:
        return [(f, t) for _, _, f, t in sorted(self.heap, key=lambda e: (e[0], e[1]), reverse=True)]


def dominance(items: Sequence[Item], pi_limited: bool = False) -> tuple[list[Item], dict[int, int]]:
    """Keep the efficient options of one slot. Returns (kept, equivalent: dropped key -> kept key with equal figures).

    With a limit on the estimated PI, less gain or more mass can be what keeps a build under the limit, so an option
    is then dropped only for another with the same gain and mass and no higher cost."""
    kept: list[Item] = []
    equivalent: dict[int, int] = {}
    for i, a in enumerate(items):
        dominated = False
        for j, b in enumerate(items):
            if i == j:
                continue
            ge = (
                b.gain == a.gain and b.mass == a.mass and b.cost <= a.cost
                if pi_limited
                else b.gain >= a.gain and b.mass <= a.mass and b.cost <= a.cost
            )
            if not ge:
                continue
            same = b.gain == a.gain and b.mass == a.mass and b.cost == a.cost
            if not same or j < i:  # strictly better, or an identical option that comes first
                dominated = True
                if same:
                    equivalent[a.key] = b.key
                break
        if not dominated:
            kept.append(a)
    return kept, equivalent


def search(
    slots: Sequence[Sequence[Item]],
    base: Totals,
    rule: str,
    score: Callable[[Totals, str], Score | None],
    limits: Limits,
    shared: Shared,
    tag: object,
    accept: Callable[[tuple[int, ...], Totals], bool] | None = None,
) -> None:
    """Search one conversion set. `slots` are the efficient options of each free slot; `base` holds the fixed parts.

    `score` returns None for a build it cannot score (it is then skipped, never ranked). It must be monotone: never lower
    for more gain, less mass or less cost, component by component.
    """
    n = len(slots)
    order = sorted(
        range(n),
        key=lambda i: (
            -(max(x.gain for x in slots[i]) - min(x.gain for x in slots[i])),
            -(max(x.mass for x in slots[i]) - min(x.mass for x in slots[i])),
            -(max(x.cost for x in slots[i]) - min(x.cost for x in slots[i])),
        ),
    )
    ordered = [sorted(slots[i], key=lambda x: (-x.gain, x.mass, x.cost)) for i in order]
    # Optimistic remainders from position p to the end.
    rem_sum = [0.0] * (n + 1)
    rem_prod = [1.0] * (n + 1)
    rem_mass = [0.0] * (n + 1)
    rem_cost = [0.0] * (n + 1)
    rem_sum_min = [0.0] * (n + 1)  # least remaining gain and most remaining mass: for the PI cap
    rem_prod_min = [1.0] * (n + 1)
    rem_mass_max = [0.0] * (n + 1)
    for p in range(n - 1, -1, -1):
        s = ordered[p]
        rem_sum_min[p] = rem_sum_min[p + 1] + min(x.gain for x in s)
        rem_prod_min[p] = rem_prod_min[p + 1] * min(1 + x.gain / 100 for x in s)
        rem_mass_max[p] = rem_mass_max[p + 1] + max(x.mass for x in s)
        rem_sum[p] = rem_sum[p + 1] + max(x.gain for x in s)
        rem_prod[p] = rem_prod[p + 1] * max(1 + x.gain / 100 for x in s)
        rem_mass[p] = rem_mass[p + 1] + min(x.mass for x in s)
        rem_cost[p] = rem_cost[p + 1] + min(x.cost for x in s)

    table = _budget_table(ordered, limits.budget_cr) if limits.budget_cr is not None else None
    position = [order.index(i) for i in range(n)]
    picked: list[int] = [0] * n
    st = shared.stats

    def visit(p: int, t: Totals) -> None:
        if not st.complete:
            return
        st.nodes += 1
        if st.nodes > shared.node_limit:
            st.complete = False
            return
        opt = Totals(
            t.gain_sum + rem_sum[p], t.gain_prod * rem_prod[p], t.mass + rem_mass[p], t.cost + rem_cost[p]
        )
        if table is not None and p < n:
            # Tighter optimistic bound under the budget: the best remaining gain (and least remaining mass) that the
            # remaining budget can buy, from a knapsack table with every price rounded down.
            b = min(table.buckets, math.floor((table.budget - t.cost) / table.step + 1e-9))
            if b < 0 or table.gain[p][b] == -math.inf:
                st.pruned_limits += 1
                return
            opt = Totals(
                min(opt.gain_sum, t.gain_sum + table.gain[p][b]),
                min(opt.gain_prod, t.gain_prod * math.exp(table.log[p][b])),
                max(opt.mass, t.mass + table.mass[p][b]),
                opt.cost,
            )
        cap = limits.pi
        if cap is not None:
            # Every completion has at least the least remaining gain and at most the most remaining mass, so its
            # estimate is at least this; and its factor (either rule) cannot exceed the cap at the heaviest mass.
            low_f = max(1 + (t.gain_sum + rem_sum_min[p]) / 100, t.gain_prod * rem_prod_min[p])
            if cap.estimate(low_f, t.mass + rem_mass_max[p]) > cap.limit + 1e-9:
                st.pruned_limits += 1
                return
            f_cap = cap.factor_cap(t.mass + rem_mass_max[p])
            opt = Totals(min(opt.gain_sum, (f_cap - 1) * 100), min(opt.gain_prod, f_cap), opt.mass, opt.cost)
        if (
            (limits.budget_cr is not None and opt.cost > limits.budget_cr + 1e-9)
            or (limits.max_mass_kg is not None and opt.mass > limits.max_mass_kg + 1e-9)
            or (limits.min_factor is not None and opt.factor(rule) < limits.min_factor - 1e-12)
        ):
            st.pruned_limits += 1
            return
        if p == n:
            st.leaves += 1
            sc = score(t, rule)
            if sc is None:
                return
            if shared.full() and sc <= shared.worst():  # type: ignore[operator]
                return
            choice = tuple(picked[position[i]] for i in range(n))
            if accept is not None and not accept(choice, t):
                st.rejected += 1
                return
            shared.offer(Found(sc, choice, t), tag)
            return
        bound = score(opt, rule)
        if bound is not None and shared.full() and bound <= shared.worst():  # type: ignore[operator]
            st.pruned_bound += 1
            return
        for x in ordered[p]:
            picked[p] = x.key
            visit(
                p + 1,
                Totals(
                    t.gain_sum + x.gain, t.gain_prod * (1 + x.gain / 100), t.mass + x.mass, t.cost + x.cost
                ),
            )

    visit(0, base)


@dataclass
class _BudgetTable:
    budget: float
    step: float
    buckets: int
    gain: list[list[float]]  # [position][budget bucket] -> max sum of gains of the slots from position on
    log: list[list[float]]  # same for the sum of log(1 + g/100), i.e. the multiplicative rule
    mass: list[list[float]]  # same for the least sum of mass changes


def _budget_table(slots: Sequence[Sequence[Item]], budget: float, buckets: int = 400) -> _BudgetTable:
    """Multiple-choice knapsack tables over the remaining slots. Prices are rounded DOWN to whole buckets, so every
    value is optimistic (a valid bound), never pessimistic; the search itself always uses the exact prices."""
    step = budget / buckets if budget > 0 else 1.0
    n = len(slots)
    neg, pos = -math.inf, math.inf
    gain = [[0.0] * (buckets + 1) for _ in range(n + 1)]
    log = [[0.0] * (buckets + 1) for _ in range(n + 1)]
    mass = [[0.0] * (buckets + 1) for _ in range(n + 1)]
    for p in range(n - 1, -1, -1):
        ws = [
            (math.floor(x.cost / step), x.gain, math.log(max(1e-12, 1 + x.gain / 100)), x.mass)
            for x in slots[p]
        ]
        ng, nl, nm = gain[p + 1], log[p + 1], mass[p + 1]
        rg, rl, rm = [neg] * (buckets + 1), [neg] * (buckets + 1), [pos] * (buckets + 1)
        for b in range(buckets + 1):
            for w, g, lg, m in ws:
                if w > b or ng[b - w] == neg:
                    continue
                rg[b] = max(rg[b], g + ng[b - w])
                rl[b] = max(rl[b], lg + nl[b - w])
                rm[b] = min(rm[b], m + nm[b - w])
        gain[p], log[p], mass[p] = rg, rl, rm
    return _BudgetTable(budget, step, buckets, gain, log, mass)


def brute_force(
    slots: Sequence[Sequence[Item]],
    base: Totals,
    rule: str,
    score: Callable[[Totals, str], Score | None],
    limits: Limits,
    k: int,
) -> list[Score]:
    """Every combination, for tests: the K best scores among efficient builds that meet the limits."""
    scores: list[Score] = []
    for combo in itertools.product(*slots):
        t = Totals(
            base.gain_sum + sum(x.gain for x in combo),
            base.gain_prod * math.prod(1 + x.gain / 100 for x in combo),
            base.mass + sum(x.mass for x in combo),
            base.cost + sum(x.cost for x in combo),
        )
        if limits.budget_cr is not None and t.cost > limits.budget_cr + 1e-9:
            continue
        if limits.max_mass_kg is not None and t.mass > limits.max_mass_kg + 1e-9:
            continue
        if limits.min_factor is not None and t.factor(rule) < limits.min_factor - 1e-12:
            continue
        if (
            limits.pi is not None
            and limits.pi.estimate(max(t.factor(ADDITIVE), t.gain_prod), t.mass) > limits.pi.limit + 1e-9
        ):
            continue
        sc = score(t, rule)
        if sc is not None:
            scores.append(sc)
    return sorted(scores, reverse=True)[:k]
