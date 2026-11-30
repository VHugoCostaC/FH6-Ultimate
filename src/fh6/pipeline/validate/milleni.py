"""Validation rules for the milleni raw JSON.

Every rule reports; none modifies data. Rules and their rationale are listed in docs/data-validation.md.
Tolerances on unit pairs allow for the source's own rounding (values are published rounded to 0.1 or 1).
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError

from fh6.pipeline.schema.milleni import (
    TOP_LEVEL_KEYS,
    Car,
    CarClass,
    ConversionOption,
    Meta,
    Option,
    PartType,
)
from fh6.pipeline.validate.issues import IssueLog

PARSER_VERSION = "milleni-v1"

# Unit factors (exact definitions)
W_PER_HP = 745.69987158227022  # mechanical horsepower
NM_PER_LBFT = 1.3558179483314004
LB_PER_KG = 1 / 0.45359237
KPH_PER_MPH = 1.609344
FT_PER_M = 1 / 0.3048

DRIVES = {"FWD", "RWD", "AWD"}
# Class names documented by the source's own class table on 2026-11-30 (docs/01 §2.3). A different set is
# reported, not rejected: the game may change.
EXPECTED_CLASS_NAMES = ["D", "C", "B", "A", "S1", "S2", "R", "X"]

NUMERIC_ATTRS = {
    "Total mass (kg)",
    "Gears",
    "Final drive",
    "Width (mm)",
    "Rim (in)",
    "Displacement (cc)",
    "Max boost (bar)",
    "Front rotor (mm)",
    "Rear rotor (mm)",
    "Front pistons",
    "Rear pistons",
}
PERCENT_RE = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?)\s*%\s*$")


@dataclass
class ValidationResult:
    meta: Meta | None
    classes: list[CarClass]
    cars: list[Car]
    issues: IssueLog
    stats: dict[str, Any] = field(default_factory=dict)


def parse_percent(value: object) -> float | None:
    """'+3.9%' -> 3.9. Returns None when the value is not a signed percentage."""
    if isinstance(value, str):
        m = PERCENT_RE.match(value)
        if m:
            return float(m.group(1))
    return None


def class_for_pi(pi: int, classes: list[CarClass]) -> str | None:
    """The first class (ordered by maxPi) whose maxPi is >= pi, per the source's own class table."""
    for c in sorted(classes, key=lambda c: c.maxPi):
        if pi <= c.maxPi:
            return c.name
    return None


def _close(a: float, b: float, rel: float = 0.01, abs_: float = 1.0) -> bool:
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))


def _declared_keys(model: type[BaseModel]) -> set[str]:
    return {f.alias or name for name, f in model.model_fields.items()}


# --------------------------------------------------------------------------------------------- document


def validate_document(doc: object) -> ValidationResult:
    log = IssueLog()
    if not isinstance(doc, Mapping):
        log.error("doc.not_object", "$", "Top level is not a JSON object", value=type(doc).__name__)
        return ValidationResult(None, [], [], log)

    for k in TOP_LEVEL_KEYS - doc.keys():
        log.error("doc.missing_key", f"$.{k}", f"Top-level key '{k}' is missing")
    for k in doc.keys() - TOP_LEVEL_KEYS:
        log.warning("doc.unknown_key", f"$.{k}", f"Unknown top-level key '{k}' (kept, not interpreted)")

    meta = _parse_meta(doc.get("meta"), log)
    classes = _parse_classes(doc.get("classes"), log)

    raw_cars = doc.get("cars")
    cars: list[Car] = []
    if not isinstance(raw_cars, list):
        log.error("doc.cars_not_list", "$.cars", "'cars' is not a list", value=type(raw_cars).__name__)
        raw_cars = []

    key_presence = _KeyPresence()
    for idx, raw in enumerate(raw_cars):
        path = f"$.cars[{idx}]"
        rid = raw.get("id") if isinstance(raw, Mapping) else None
        if not isinstance(raw, Mapping):
            log.error("car.not_object", path, "Car record is not an object", value=type(raw).__name__)
            continue
        key_presence.observe(raw, rid)
        try:
            car = Car.model_validate(raw)
        except ValidationError as e:
            for err in e.errors()[:20]:
                loc = ".".join(str(x) for x in err["loc"])
                log.error("car.parse_error", f"{path}.{loc}", err["msg"], rid, err.get("input"))
            continue
        cars.append(car)

    if meta and meta.carCount is not None and meta.carCount != len(raw_cars):
        log.error(
            "meta.car_count_mismatch",
            "$.meta.carCount",
            f"meta.carCount is {meta.carCount} but the file has {len(raw_cars)} car records",
            value={"carCount": meta.carCount, "records": len(raw_cars)},
        )

    key_presence.report(log, len(raw_cars))
    _check_identity(cars, log)
    for car in cars:
        _check_car(car, classes, log)
    _report_nulls(cars, log)

    stats = _stats(cars, classes, meta, len(raw_cars))
    return ValidationResult(meta, classes, cars, log, stats)


def _parse_meta(raw: object, log: IssueLog) -> Meta | None:
    if not isinstance(raw, Mapping):
        log.error("meta.invalid", "$.meta", "'meta' is missing or not an object")
        return None
    try:
        meta = Meta.model_validate(raw)
    except ValidationError as e:
        log.error("meta.invalid", "$.meta", str(e))
        return None
    for k in meta.model_extra or {}:
        log.warning("meta.unknown_key", f"$.meta.{k}", f"Unknown meta key '{k}'")
    return meta


def _parse_classes(raw: object, log: IssueLog) -> list[CarClass]:
    if not isinstance(raw, list):
        log.error("classes.invalid", "$.classes", "'classes' is missing or not a list")
        return []
    classes: list[CarClass] = []
    for i, c in enumerate(raw):
        try:
            classes.append(CarClass.model_validate(c))
        except ValidationError as e:
            log.error("classes.parse_error", f"$.classes[{i}]", str(e), value=c)
    by_id = sorted(classes, key=lambda c: c.id)
    max_pis = [c.maxPi for c in by_id]
    if max_pis != sorted(max_pis) or len(set(max_pis)) != len(max_pis):
        log.error(
            "classes.order",
            "$.classes",
            "Class maxPi values are not strictly increasing by id",
            value=max_pis,
        )
    names = [c.name for c in by_id]
    if names != EXPECTED_CLASS_NAMES:
        log.warning(
            "classes.names_changed",
            "$.classes",
            f"Class names differ from those documented on 2026-11-30 ({EXPECTED_CLASS_NAMES})",
            value=names,
        )
    if by_id and by_id[-1].maxPi != 999:
        log.warning("classes.top_not_999", "$.classes", "Top class maxPi is not 999", value=by_id[-1].maxPi)
    return classes


# --------------------------------------------------------------------------------------------- keys


class _KeyPresence:
    """Aggregates missing/unknown keys per car instead of one issue per record."""

    def __init__(self) -> None:
        self.declared = _declared_keys(Car)
        self.missing: dict[str, list[object]] = defaultdict(list)
        self.unknown: dict[str, list[object]] = defaultdict(list)

    def observe(self, raw: Mapping[str, Any], rid: object) -> None:
        for k in self.declared - raw.keys():
            self.missing[k].append(rid)
        for k in raw.keys() - self.declared:
            self.unknown[k].append(rid)

    def report(self, log: IssueLog, n: int) -> None:
        for k, ids in sorted(self.missing.items()):
            log.warning(
                "car.missing_key",
                f"$.cars[*].{k}",
                f"Key '{k}' is absent on {len(ids)} of {n} cars (left empty, not filled)",
                value={"count": len(ids), "sample_ids": ids[:10]},
            )
        for k, ids in sorted(self.unknown.items()):
            log.warning(
                "car.unknown_key",
                f"$.cars[*].{k}",
                f"Unknown key '{k}' on {len(ids)} of {n} cars (kept, not interpreted)",
                value={"count": len(ids), "sample_ids": ids[:10]},
            )


# --------------------------------------------------------------------------------------------- per car


def _check_identity(cars: list[Car], log: IssueLog) -> None:
    for cid, n in Counter(c.id for c in cars).items():
        if n > 1:
            log.error("car.duplicate_id", "$.cars[*].id", f"Car id {cid} appears {n} times", cid)
    for name, n in Counter(c.name for c in cars).items():
        if n > 1:
            log.warning(
                "car.duplicate_name", "$.cars[*].name", f"Car name '{name}' appears {n} times", value=name
            )


def _check_car(car: Car, classes: list[CarClass], log: IssueLog) -> None:
    rid = car.id
    p = f"$.cars[id={rid}]"

    # PI and class
    for fname, value in (("pi", car.pi), ("maxPi", car.maxPi)):
        if value is not None and not 100 <= value <= 999:
            log.error("car.pi_out_of_range", f"{p}.{fname}", f"{fname} {value} outside 100-999", rid, value)
    if classes:
        for pi_field, cls_field in (("pi", "cls"), ("maxPi", "maxCls")):
            pi, cls = getattr(car, pi_field), getattr(car, cls_field)
            if pi is not None and cls is not None:
                expected = class_for_pi(pi, classes)
                if expected != cls:
                    log.warning(
                        "car.class_mismatch",
                        f"{p}.{cls_field}",
                        f"{cls_field}={cls} but {pi_field}={pi} falls in class {expected} per the class table",
                        rid,
                        {"pi": pi, "cls": cls, "expected": expected},
                    )
    if car.pi is not None and car.maxPi is not None and car.maxPi < car.pi:
        log.warning("car.maxpi_below_pi", f"{p}.maxPi", "maxPi is below stock pi", rid, [car.pi, car.maxPi])

    # Drivetrain
    if car.drive is not None and car.drive not in DRIVES:
        log.warning("car.unknown_drive", f"{p}.drive", f"Unknown drive '{car.drive}'", rid, car.drive)
    for d in car.driveSwaps:
        if d not in DRIVES:
            log.warning("car.unknown_drive_swap", f"{p}.driveSwaps", f"Unknown drive swap '{d}'", rid, d)
        elif d == car.drive:
            log.warning(
                "car.drive_swap_is_stock", f"{p}.driveSwaps", "Drive swap equals the stock drive", rid, d
            )

    # Unit pairs: both values are published by the source; they must agree within rounding.
    pairs: Iterable[tuple[str, float | None, str, float | None, float]] = (
        ("kw", car.kw, "hp", car.hp, 1000 / W_PER_HP),
        ("nm", car.nm, "lbft", car.lbft, 1 / NM_PER_LBFT),
        ("kg", car.kg, "lb", car.lb, LB_PER_KG),
        ("topMph", car.topMph, "topKph", car.topKph, KPH_PER_MPH),
        ("b60m", car.b60m, "b60ft", car.b60ft, FT_PER_M),
        ("b100m", car.b100m, "b100ft", car.b100ft, FT_PER_M),
    )
    for a_name, a, b_name, b, factor in pairs:
        if a is not None and b is not None and not _close(a * factor, b):
            log.warning(
                "car.unit_mismatch",
                f"{p}.{b_name}",
                f"{a_name}={a} converts to {a * factor:.2f} {b_name}, source says {b}",
                rid,
                {a_name: a, b_name: b},
            )
        elif (a is None) != (b is None):
            log.warning(
                "car.unit_pair_incomplete",
                f"{p}.{b_name if b is None else a_name}",
                f"Only one of {a_name}/{b_name} is present",
                rid,
                {a_name: a, b_name: b},
            )

    # Ranges
    if car.frontPct is not None and not 0 < car.frontPct < 100:
        log.warning("car.range", f"{p}.frontPct", "frontPct outside 0-100", rid, car.frontPct)
    if car.ratings is not None:
        for k, v in car.ratings.model_dump(exclude_none=True).items():
            if isinstance(v, int | float) and not 0 <= v <= 10:
                log.warning("car.range", f"{p}.ratings.{k}", f"Rating {k}={v} outside 0-10", rid, v)
    for k in ("lat60", "lat120"):
        v = getattr(car, k)
        if v is not None and not 0 < v < 5:
            log.warning("car.range", f"{p}.{k}", f"{k}={v} g is implausible", rid, v)
    if car.price is not None and car.price < 0:
        log.warning("car.range", f"{p}.price", "Negative price", rid, car.price)
    if car.gears is not None and not 1 <= car.gears <= 12:
        log.warning("car.range", f"{p}.gears", "Gear count outside 1-12", rid, car.gears)
    if car.year is not None and car.year < 1880:
        log.warning("car.range", f"{p}.year", "Year before 1880", rid, car.year)

    # Engine summary vs car figures
    ei = car.engineInfo
    if ei is not None and ei.hp is not None and car.hp is not None and not _close(ei.hp, car.hp):
        log.warning(
            "car.engine_hp_mismatch",
            f"{p}.engineInfo.hp",
            "engineInfo.hp differs from car hp",
            rid,
            [ei.hp, car.hp],
        )

    if car.detail is not None:
        _check_curve(car, log)
        _check_upgrades(car, log)
    else:
        log.warning("car.no_detail", f"{p}.detail", "Car has no detail (no curve, no upgrades)", rid)


def _check_curve(car: Car, log: IssueLog) -> None:
    assert car.detail is not None
    curve = car.detail.curve
    rid = car.id
    p = f"$.cars[id={rid}].detail.curve"
    if curve is None:
        log.warning("curve.missing", p, "No torque curve", rid)
        return
    n = {len(curve.rpm), len(curve.nm), len(curve.kw)}
    if len(n) != 1:
        log.error(
            "curve.length_mismatch",
            p,
            "rpm/nm/kw arrays differ in length",
            rid,
            [len(curve.rpm), len(curve.nm), len(curve.kw)],
        )
        return
    if any(b <= a for a, b in zip(curve.rpm, curve.rpm[1:], strict=False)):
        log.warning("curve.rpm_not_increasing", f"{p}.rpm", "rpm values are not strictly increasing", rid)
    # Power = torque x angular speed. Published values are rounded to 0.1, so compare with a small tolerance.
    worst = 0.0
    for rpm, nm, kw in zip(curve.rpm, curve.nm, curve.kw, strict=True):
        expected = nm * rpm * 2 * math.pi / 60 / 1000
        if rpm > 0:
            worst = max(worst, abs(expected - kw) - max(0.15, 0.002 * kw))
    if worst > 0:
        log.warning(
            "curve.power_torque_inconsistent",
            p,
            f"kW differs from N·m x rpm by up to {worst:.2f} kW beyond rounding",
            rid,
            round(worst, 3),
        )
    if curve.peak is not None and curve.kw:
        if curve.peak.kw is not None and not _close(curve.peak.kw, max(curve.kw), abs_=0.2):
            log.warning(
                "curve.peak_mismatch",
                f"{p}.peak.kw",
                "peak.kw differs from the curve maximum",
                rid,
                [curve.peak.kw, max(curve.kw)],
            )
        if curve.peak.hp is not None and car.hp is not None and not _close(curve.peak.hp, car.hp):
            log.warning(
                "curve.peak_hp_mismatch",
                f"{p}.peak.hp",
                "peak.hp differs from car hp",
                rid,
                [curve.peak.hp, car.hp],
            )


def _check_option_list(
    car_id: int, path: str, ptype: PartType, log: IssueLog, in_conversion: bool = False
) -> None:
    stocks = [o for o in ptype.options if o.stock]
    # A slot that a conversion adds (e.g. Twin Turbo after an aspiration swap) did not exist on the stock car,
    # so it legitimately has no stock option. Observed on the real file 2026-11-30 (docs/data-validation.md).
    zero_ok = in_conversion and not stocks
    if len(stocks) != 1 and not zero_ok:
        log.warning(
            "upgrade.stock_count",
            path,
            f"'{ptype.type}' has {len(stocks)} stock options (expected 1)",
            car_id,
            [o.name for o in stocks],
        )
    ids = [o.id for o in ptype.options if o.id is not None]
    for oid, n in Counter(ids).items():
        if n > 1:
            log.warning(
                "upgrade.duplicate_option_id", path, f"Option id {oid} repeats in '{ptype.type}'", car_id, oid
            )
    for o in ptype.options:
        _check_option(car_id, f"{path}.options[{o.name}]", o, log)


def _check_option(car_id: int, path: str, o: Option, log: IssueLog) -> None:
    if o.price is not None and o.price < 0:
        log.warning("upgrade.negative_price", f"{path}.price", "Negative price", car_id, o.price)
    if o.stock and o.price not in (None, 0):
        log.warning(
            "upgrade.stock_has_price", f"{path}.price", "Stock option has a non-zero price", car_id, o.price
        )
    for k, v in o.attrs.items():
        if k == "Torque gain" and parse_percent(v) is None:
            log.warning(
                "upgrade.bad_percent",
                f"{path}.attrs.{k}",
                "Torque gain is not a signed percentage",
                car_id,
                v,
            )
        elif k in NUMERIC_ATTRS and not (isinstance(v, int | float) and not isinstance(v, bool)):
            log.warning(
                "upgrade.non_numeric_attr", f"{path}.attrs.{k}", f"Attribute '{k}' is not numeric", car_id, v
            )


def _check_upgrades(car: Car, log: IssueLog) -> None:
    assert car.detail is not None
    rid = car.id
    base = f"$.cars[id={rid}].detail"
    for area in car.detail.upgrades:
        for t in area.types:
            _check_option_list(rid, f"{base}.upgrades[{area.area}][{t.type}]", t, log)
            if t.part == "WeightReduction":
                _check_mass(car, t, log)
    conv_lists: dict[str, list[ConversionOption]] = {
        "engineOptions": car.detail.engineOptions,
        "drivetrainOptions": car.detail.drivetrainOptions,
        "bodyOptions": car.detail.bodyOptions,
        "motorOptions": car.detail.motorOptions,
        "aspirationOptions": car.detail.aspirationOptions,
    }
    for list_name, convs in conv_lists.items():
        if convs and sum(1 for c in convs if c.stock) != 1:
            log.warning(
                "conversion.stock_count",
                f"{base}.{list_name}",
                f"{list_name} has {sum(1 for c in convs if c.stock)} stock entries (expected 1)",
                rid,
            )
        for c in convs:
            for sub in c.parts:
                _check_option_list(
                    rid, f"{base}.{list_name}[{c.name}].parts[{sub.type}]", sub, log, in_conversion=True
                )


def _check_mass(car: Car, wr: PartType, log: IssueLog) -> None:
    """The stock weight-reduction option states the car's total mass; it must match the car's kg."""
    stock = next((o for o in wr.options if o.stock), None)
    if stock is None or car.kg is None:
        return
    total = stock.attrs.get("Total mass (kg)")
    if isinstance(total, int | float) and not _close(float(total), car.kg, abs_=1.0, rel=0.002):
        log.warning(
            "car.mass_mismatch",
            f"$.cars[id={car.id}].kg",
            "Stock 'Total mass (kg)' differs from car kg",
            car.id,
            [total, car.kg],
        )


# --------------------------------------------------------------------------------------------- nulls & stats

NULL_TRACKED = [n for n in Car.model_fields if n not in {"detail", "driveSwaps", "swaps"}]


def _report_nulls(cars: list[Car], log: IssueLog) -> None:
    for name in NULL_TRACKED:
        ids = [c.id for c in cars if getattr(c, name) is None]
        if ids:
            log.info(
                "car.null_value",
                f"$.cars[*].{name}",
                f"'{name}' is empty on {len(ids)} of {len(cars)} cars (kept empty)",
                value={"count": len(ids), "sample_ids": ids[:15]},
            )


def _stats(cars: list[Car], classes: list[CarClass], meta: Meta | None, raw_count: int) -> dict[str, Any]:
    n_types = n_opts = n_conv = n_conv_opts = 0
    areas: Counter[str] = Counter()
    for c in cars:
        if c.detail is None:
            continue
        for a in c.detail.upgrades:
            areas[a.area] += 1
            for t in a.types:
                n_types += 1
                n_opts += len(t.options)
        for lst in (
            c.detail.engineOptions,
            c.detail.drivetrainOptions,
            c.detail.bodyOptions,
            c.detail.motorOptions,
            c.detail.aspirationOptions,
        ):
            n_conv += len(lst)
            n_conv_opts += sum(len(t.options) for conv in lst for t in conv.parts)
    return {
        "source_generated": meta.generated if meta else None,
        "car_records": raw_count,
        "cars_parsed": len(cars),
        "classes": [{"name": k.name, "maxPi": k.maxPi} for k in sorted(classes, key=lambda k: k.maxPi)],
        "cars_per_class": dict(Counter(c.cls or "unknown" for c in cars)),
        "cars_per_drive": dict(Counter(c.drive or "unknown" for c in cars)),
        "upgrade_part_types": n_types,
        "upgrade_options": n_opts,
        "conversion_entries": n_conv,
        "conversion_subtree_options": n_conv_opts,
        "cars_per_area": dict(areas),
    }
