"""SYNTHETIC test document in the milleni format. NOT GAME DATA.

All names and numbers are invented for parser and rule tests only. They are internally consistent (unit pairs,
curve power = torque x rpm) so that a clean document produces no warnings. Never use them as car data.
"""

from __future__ import annotations

import copy
import math
from typing import Any

CLASSES = [
    {"id": 0, "name": "D", "maxPi": 400, "maxIndex": 0.1, "color": "#000001"},
    {"id": 1, "name": "C", "maxPi": 500, "maxIndex": 0.2, "color": "#000002"},
    {"id": 2, "name": "B", "maxPi": 600, "maxIndex": 0.3, "color": "#000003"},
    {"id": 3, "name": "A", "maxPi": 700, "maxIndex": 0.4, "color": "#000004"},
    {"id": 4, "name": "S1", "maxPi": 800, "maxIndex": 0.5, "color": "#000005"},
    {"id": 5, "name": "S2", "maxPi": 900, "maxIndex": 0.6, "color": "#000006"},
    {"id": 6, "name": "R", "maxPi": 998, "maxIndex": 0.7, "color": "#000007"},
    {"id": 7, "name": "X", "maxPi": 999, "maxIndex": 1.0, "color": "#000008"},
]


def _curve(peak_nm: float, redline: int) -> dict[str, Any]:
    rpm = list(range(0, redline + 1, 500))
    nm = [round(peak_nm * (0.6 + 0.4 * math.sin(math.pi * r / redline)), 1) for r in rpm]
    kw = [round(t * r * 2 * math.pi / 60 / 1000, 1) for t, r in zip(nm, rpm, strict=True)]
    i = max(range(len(kw)), key=kw.__getitem__)
    j = max(range(len(nm)), key=nm.__getitem__)
    return {
        "rpm": rpm,
        "nm": nm,
        "kw": kw,
        "peak": {
            "kw": kw[i],
            "hp": round(kw[i] * 1000 / 745.7),
            "nm": nm[j],
            "lbft": round(nm[j] / 1.35582),
            "kwRpm": rpm[i],
            "nmRpm": rpm[j],
            "redline": redline,
        },
    }


def _opt(
    oid: int, name: str, level: int, stock: bool, price: int, mass: float | None, attrs: dict[str, Any]
) -> dict[str, Any]:
    return {
        "id": oid,
        "name": name,
        "level": level,
        "stock": stock,
        "price": price,
        "massKg": mass,
        "mfr": None,
        "attrs": attrs,
    }


def car(cid: int, pi: int, cls: str, kg: float, peak_nm: float, drive: str = "RWD") -> dict[str, Any]:
    curve = _curve(peak_nm, 7000)
    peak = curve["peak"]
    kw = peak["kw"]
    hp = round(kw * 1000 / 745.7)
    nm = peak["nm"]
    base = cid * 1000
    return {
        "id": cid,
        "name": f"2000 Testmake Model {cid}",
        "year": 2000,
        "make": "Testmake",
        "model": f"Model {cid}",
        "country": "Testland",
        "region": "Test",
        "type": "Test Cars",
        "typeGroup": "Test",
        "rarity": "Common",
        "source": "Autoshow",
        "sourceDetail": None,
        "cls": cls,
        "pi": pi,
        "maxPi": min(pi + 100, 999),
        "maxCls": None,
        "price": 10000,
        "added": 0,
        "addedDate": None,
        "drive": drive,
        "driveSwaps": ["AWD"] if drive != "AWD" else ["RWD"],
        "placement": "Front",
        "engine": "Test I4",
        "engineInfo": {
            "name": "Test I4",
            "gameName": "T I4",
            "family": "I4",
            "layout": "I",
            "cyl": 4,
            "asp": "NA",
            "dispL": 2.0,
            "diesel": False,
            "from": None,
            "fromId": None,
            "hp": hp,
            "kw": round(kw),
            "nm": round(nm),
            "lbft": round(nm / 1.35582),
        },
        "swaps": [],
        "aspiration": "NA",
        "cylinders": 4,
        "displacementL": 2.0,
        "gears": 6,
        "ev": False,
        "hp": hp,
        "kw": round(kw),
        "hpRpm": peak["kwRpm"],
        "nm": round(nm),
        "lbft": round(nm / 1.35582),
        "nmRpm": peak["nmRpm"],
        "redline": 7000,
        "kg": kg,
        "lb": round(kg / 0.45359237),
        "frontPct": 55,
        "pwrKgPerHp": round(kg / hp, 2),
        "topKph": 200.0,
        "topMph": round(200 / 1.609344, 1),
        "t60": 6.0,
        "t100": 14.0,
        "accelSource": "screen",
        "qmTime": 14.5,
        "qmMph": 100.0,
        "b60m": 35.0,
        "b60ft": round(35 / 0.3048, 1),
        "b100m": 90.0,
        "b100ft": round(90 / 0.3048, 1),
        "lat60": 0.9,
        "lat120": 0.95,
        "ratings": {
            "speed": 5.0,
            "handling": 5.0,
            "accel": 5.0,
            "launch": 5.0,
            "braking": 5.0,
            "offroad": 5.0,
        },
        "tires": {"front": "225/45 R17", "rear": "225/45 R17"},
        "flags": {
            "unobtainable": False,
            "autoshow": True,
            "wheelspin": False,
            "dlc": None,
            "barnFind": False,
            "treasure": False,
            "reward": False,
        },
        "img": None,
        "makeLogo": None,
        "detail": {
            "curve": curve,
            "upgrades": [
                {
                    "area": "Engine",
                    "types": [
                        {
                            "type": "Intake",
                            "part": "Intake",
                            "category": "Engine",
                            "options": [
                                _opt(base, "Stock Intake", 1, True, 0, None, {"Grade": "Street Intake"}),
                                _opt(
                                    base + 2, "Sport Intake", 2, False, 1000, -1.0, {"Torque gain": "+2.0%"}
                                ),
                                _opt(base + 3, "Race Intake", 3, False, 1500, -2.0, {"Torque gain": "+4.0%"}),
                            ],
                        },
                    ],
                },
                {
                    "area": "Platform and Handling",
                    "types": [
                        {
                            "type": "Weight Reduction",
                            "part": "WeightReduction",
                            "category": "CarBody",
                            "options": [
                                _opt(
                                    base, "Stock Weight Reduction", 0, True, 0, None, {"Total mass (kg)": kg}
                                ),
                                _opt(
                                    base + 1,
                                    "Street Weight Reduction",
                                    1,
                                    False,
                                    800,
                                    -20.0,
                                    {"Total mass (kg)": kg - 20},
                                ),
                            ],
                        },
                    ],
                },
            ],
            "presets": [],
            "engineOptions": [
                {**_opt(base, "T I4", 0, True, 0, None, {"Engine": "Test I4"}), "parts": []},
            ],
            "drivetrainOptions": [],
            "bodyOptions": [],
            "motorOptions": [],
            "aspirationOptions": [
                {
                    "name": "Stock - Naturally Aspirated",
                    "level": 1,
                    "stock": True,
                    "price": None,
                    "massKg": None,
                    "mfr": None,
                    "attrs": {},
                    "parts": [
                        {
                            "area": "Engine",
                            "type": "Intake Manifold / Throttle Body",
                            "part": "Manifold",
                            "category": "Engine",
                            "options": [
                                _opt(base, "Stock Intake Manifold", 1, True, 0, None, {}),
                                _opt(
                                    base + 2,
                                    "Sport Intake Manifold",
                                    2,
                                    False,
                                    1200,
                                    None,
                                    {"Torque gain": "+3.0%"},
                                ),
                            ],
                        },
                    ],
                },
            ],
        },
    }


def document() -> dict[str, Any]:
    cars = [car(9001, 350, "D", 1200.0, 200.0), car(9002, 650, "A", 1500.0, 450.0, drive="AWD")]
    for c in cars:
        c["maxCls"] = {450: "C", 750: "S1"}[c["maxPi"]]
    return {
        "meta": {
            "generated": "2000-01-01",
            "carCount": len(cars),
            "source": "SYNTHETIC TEST DATA",
            "maxPiBasis": "synthetic",
        },
        "classes": copy.deepcopy(CLASSES),
        "cars": cars,
    }
