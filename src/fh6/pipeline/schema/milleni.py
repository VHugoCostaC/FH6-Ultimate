"""Typed model of the milleni raw JSON (format observed 2026-11-30, file generated 2026-11-02).

Rules:
- Every key seen in the observed file is declared. Unknown keys are kept (extra="allow") and reported by the
  validator, never silently dropped.
- Missing values stay None. Nothing here supplies defaults for data values.
- Each car is parsed on its own, so one malformed record cannot hide the others.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

AttrValue = str | int | float | bool | None


class _Model(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)


class Meta(_Model):
    generated: str | None = None
    carCount: int | None = None
    source: str | None = None
    maxPiBasis: str | None = None


class CarClass(_Model):
    id: int
    name: str
    maxPi: int
    maxIndex: float | None = None
    color: str | None = None


class EngineInfo(_Model):
    name: str | None = None
    gameName: str | None = None
    family: str | None = None
    layout: str | None = None
    cyl: int | None = None
    asp: str | None = None
    dispL: float | None = None
    diesel: bool | None = None
    from_: str | None = Field(default=None, alias="from")
    fromId: int | None = None
    hp: float | None = None
    kw: float | None = None
    nm: float | None = None
    lbft: float | None = None

    model_config = ConfigDict(extra="allow", frozen=True, populate_by_name=True)


class EngineSwap(EngineInfo):
    price: float | None = None


class Ratings(_Model):
    speed: float | None = None
    handling: float | None = None
    accel: float | None = None
    launch: float | None = None
    braking: float | None = None
    offroad: float | None = None


class Tires(_Model):
    front: str | None = None
    rear: str | None = None


class Flags(_Model):
    unobtainable: bool | None = None
    autoshow: bool | None = None
    wheelspin: bool | None = None
    dlc: str | bool | None = None
    barnFind: bool | None = None
    treasure: bool | None = None
    reward: bool | None = None


class CurvePeak(_Model):
    kw: float | None = None
    hp: float | None = None
    nm: float | None = None
    lbft: float | None = None
    kwRpm: float | None = None
    nmRpm: float | None = None
    redline: float | None = None


class Curve(_Model):
    rpm: list[float]
    nm: list[float]
    kw: list[float]
    peak: CurvePeak | None = None


class Option(_Model):
    id: int | None = None
    name: str
    level: int | None = None
    stock: bool
    price: float | None = None
    massKg: float | None = None
    mfr: str | None = None
    attrs: dict[str, AttrValue] = {}


class PartType(_Model):
    type: str
    part: str
    category: str
    options: list[Option]


class Area(_Model):
    area: str
    types: list[PartType]


class SubPartType(PartType):
    """A part type inside a conversion's sub-tree carries its area too."""

    area: str


class ConversionOption(Option):
    parts: list[SubPartType] = []


class Detail(_Model):
    curve: Curve | None = None
    upgrades: list[Area] = []
    presets: list[Any] = []
    engineOptions: list[ConversionOption] = []
    drivetrainOptions: list[ConversionOption] = []
    bodyOptions: list[ConversionOption] = []
    motorOptions: list[ConversionOption] = []
    aspirationOptions: list[ConversionOption] = []


class Car(_Model):
    id: int
    name: str
    year: int | None = None
    make: str | None = None
    model: str | None = None
    country: str | None = None
    region: str | None = None
    type: str | None = None
    typeGroup: str | None = None
    rarity: str | None = None
    source: str | None = None
    sourceDetail: str | None = None
    cls: str | None = None
    pi: int | None = None
    maxPi: int | None = None
    maxCls: str | None = None
    price: float | None = None
    added: int | None = None
    addedDate: str | None = None
    drive: str | None = None
    driveSwaps: list[str] = []
    placement: str | None = None
    engine: str | None = None
    engineInfo: EngineInfo | None = None
    swaps: list[EngineSwap] = []
    aspiration: str | None = None
    cylinders: int | None = None
    displacementL: float | None = None
    gears: int | None = None
    ev: bool | None = None
    hp: float | None = None
    kw: float | None = None
    hpRpm: float | None = None
    nm: float | None = None
    lbft: float | None = None
    nmRpm: float | None = None
    redline: float | None = None
    kg: float | None = None
    lb: float | None = None
    frontPct: float | None = None
    pwrKgPerHp: float | None = None
    topKph: float | None = None
    topMph: float | None = None
    t60: float | None = None
    t100: float | None = None
    accelSource: str | None = None
    qmTime: float | None = None
    qmMph: float | None = None
    b60m: float | None = None
    b60ft: float | None = None
    b100m: float | None = None
    b100ft: float | None = None
    lat60: float | None = None
    lat120: float | None = None
    ratings: Ratings | None = None
    tires: Tires | None = None
    flags: Flags | None = None
    img: str | None = None
    makeLogo: str | None = None
    detail: Detail | None = None


TOP_LEVEL_KEYS = {"meta", "classes", "cars"}
