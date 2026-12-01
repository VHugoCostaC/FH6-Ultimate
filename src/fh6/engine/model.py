"""Engine data model. Built from the database by repo.py; everything else in the engine is pure."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CONVERSION_KINDS = ("engine", "motor", "drivetrain", "aspiration", "body")
"""Shop order: engine/motor, then drivetrain, then aspiration, then body (doc 03 §4.1)."""


@dataclass(frozen=True)
class Option:
    id: int
    source_option_id: int | None
    name: str
    level: int | None
    is_stock: bool
    price_cr: float | None
    mass_kg: float | None
    manufacturer: str | None
    attrs: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Slot:
    area: str
    slot_type: str
    part_key: str
    category: str
    options: tuple[Option, ...]

    @property
    def stock(self) -> Option | None:
        return next((o for o in self.options if o.is_stock), None)


@dataclass(frozen=True)
class Conversion:
    id: int
    kind: str
    name: str
    is_stock: bool
    price_cr: float | None
    mass_kg: float | None
    attrs: dict[str, Any]
    sub_tree: tuple[Slot, ...]


@dataclass(frozen=True)
class StockCar:
    car_id: int
    name: str
    pi: int | None
    class_code: str | None
    mass_kg: float | None
    front_pct: float | None
    power_kw: float | None
    power_hp: float | None
    torque_nm: float | None
    torque_lbft: float | None
    power_rpm: float | None
    torque_rpm: float | None
    curve_rpm: tuple[float, ...]
    curve_nm: tuple[float, ...]
    curve_kw: tuple[float, ...]


@dataclass(frozen=True)
class CarTree:
    car: StockCar
    base: tuple[Slot, ...]
    conversions: dict[str, tuple[Conversion, ...]]


@dataclass(frozen=True)
class BuildSpec:
    """What the user picked. Conversions by kind (missing kind = stock entry); parts by slot type (missing = stock)."""

    car_id: int
    conversions: dict[str, int] = field(default_factory=dict)
    parts: dict[str, int] = field(default_factory=dict)
