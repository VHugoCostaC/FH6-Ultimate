"""Slot resolution and build validation.

Resolution rule (doc 08 §2). Structure verified on the source data, behaviour in the game NOT yet verified:
  1. Start from the car's base slots.
  2. For each conversion kind, in shop order, take the chosen entry (default: the kind's stock entry).
     Remove every base slot whose type appears in the sub-tree of the kind's stock entry, or in the chosen entry's
     sub-tree, then add the chosen entry's sub-tree slots.
  This reproduces what the source's editor shows, e.g. choosing Twin Turbo adds Twin Turbo and Intercooler and removes
  Intake Manifold (doc 02 §3).
A build is valid when every chosen option belongs to a slot of the resolved set and every resolved slot has a choice
(a slot a conversion adds may have no stock option, so the user must pick one).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from fh6.engine.model import CONVERSION_KINDS, BuildSpec, CarTree, Conversion, Option, Slot


@dataclass
class Problem:
    level: str  # 'error' blocks the build; 'warning' is shown with the result
    code: str
    message: str
    slot_type: str | None = None


@dataclass
class Resolved:
    conversions: dict[str, Conversion]
    slots: list[Slot]
    slot_origin: dict[str, str | None]  # slot type -> conversion kind that brought it (None = base tree)
    choices: dict[str, Option]  # slot type -> chosen option
    problems: list[Problem] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not any(p.level == "error" for p in self.problems)


def resolve(tree: CarTree, spec: BuildSpec) -> Resolved:
    problems: list[Problem] = []
    chosen: dict[str, Conversion] = {}
    for kind, chosen_id in spec.conversions.items():
        if kind not in CONVERSION_KINDS:
            problems.append(Problem("error", "conversion.unknown_kind", f"Unknown conversion kind '{kind}'"))
        elif not any(c.id == chosen_id for c in tree.conversions.get(kind, ())):
            problems.append(
                Problem(
                    "error",
                    "conversion.not_offered",
                    f"Conversion {chosen_id} is not offered for {kind} on this car",
                )
            )

    slots: dict[str, Slot] = {s.slot_type: s for s in tree.base}
    if len(slots) != len(tree.base):
        problems.append(
            Problem(
                "warning",
                "slot.duplicate_type",
                "A slot type repeats in this car's tree; only the last is used",
            )
        )
    origin: dict[str, str | None] = {s.slot_type: None for s in tree.base}
    for kind in CONVERSION_KINDS:
        entries = tree.conversions.get(kind, ())
        if not entries:
            continue
        stock = next((c for c in entries if c.is_stock), None)
        pick = next((c for c in entries if c.id == spec.conversions.get(kind)), None) or stock
        if pick is None:
            problems.append(
                Problem("warning", "conversion.no_stock", f"No stock entry for {kind}; none applied")
            )
            continue
        chosen[kind] = pick
        replaced = {s.slot_type for s in pick.sub_tree} | (
            {s.slot_type for s in stock.sub_tree} if stock else set()
        )
        for t in replaced:
            slots.pop(t, None)
            origin.pop(t, None)
        for s in pick.sub_tree:
            slots[s.slot_type] = s
            origin[s.slot_type] = kind

    if "engine" in chosen and not chosen["engine"].is_stock and "aspiration" in tree.conversions:
        problems.append(
            Problem(
                "warning",
                "conversion.unverified_combination",
                "The source lists aspiration options for the stock engine; with an engine swap they may differ in game.",
            )
        )

    choices: dict[str, Option] = {}
    for t, opt_id in spec.parts.items():
        slot = slots.get(t)
        if slot is None:
            problems.append(
                Problem(
                    "error", "part.slot_not_available", f"'{t}' is not available with these conversions", t
                )
            )
            continue
        opt = next((o for o in slot.options if o.id == opt_id), None)
        if opt is None:
            problems.append(
                Problem("error", "part.not_offered", f"Option {opt_id} is not offered in '{t}'", t)
            )
            continue
        choices[t] = opt
    for t, slot in slots.items():
        if t in choices:
            continue
        if slot.stock is not None:
            choices[t] = slot.stock
        else:
            problems.append(Problem("error", "part.choice_required", f"Choose an option for '{t}'", t))

    return Resolved(chosen, list(slots.values()), origin, choices, problems)
