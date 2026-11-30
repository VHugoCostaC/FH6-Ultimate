"""What each vehicle column holds, its unit, and how much it can be trusted.

The status says where a value comes from. It repeats the milleni source's own statement (doc 01 §2.2): its values are the
game's stock figures "except braking, 0-60, 0-100 and the quarter mile, converted from the game data to the game's current
stats screen (estimates), and lateral g on a few cars (the simulation's)". We have not checked these values against the
game ourselves; the status records the source's claim, and the UI shows it next to each value.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

Status = Literal["game", "source_estimate", "game_or_source_sim", "source_derived"]

STATUS_TEXT: dict[Status, str] = {
    "game": "Game data, as stated by the source (not yet checked against the game by us)",
    "source_estimate": "Estimate: converted by the source from game data to the in-game stats screen",
    "game_or_source_sim": "Game data for most cars; the source's own simulation for a few cars, which it does not mark",
    "source_derived": "Computed by the source from other game values",
}


@dataclass(frozen=True)
class FieldInfo:
    column: str
    label: str
    unit: str | None
    group: str
    status: Status
    source_field: str


def _f(
    column: str, label: str, unit: str | None, group: str, source_field: str, status: Status = "game"
) -> FieldInfo:
    return FieldInfo(column, label, unit, group, status, source_field)


FIELDS: list[FieldInfo] = [
    _f("name", "Name", None, "identity", "name"),
    _f("year", "Year", None, "identity", "year"),
    _f("make", "Make", None, "identity", "make"),
    _f("model", "Model", None, "identity", "model"),
    _f("country", "Country", None, "identity", "country"),
    _f("region", "Region", None, "identity", "region"),
    _f("type", "Type", None, "identity", "type"),
    _f("type_group", "Type group", None, "identity", "typeGroup"),
    _f("rarity", "Rarity", None, "availability", "rarity"),
    _f("unlock_source", "Obtained from", None, "availability", "source"),
    _f("unlock_detail", "Obtained from (detail)", None, "availability", "sourceDetail"),
    _f("price_cr", "Price", "CR", "availability", "price"),
    _f("added_update", "Added in update", None, "availability", "added"),
    _f("added_date", "Added on", None, "availability", "addedDate"),
    _f("class_code", "Class", None, "performance index", "cls"),
    _f("pi", "PI", None, "performance index", "pi"),
    _f("max_pi", "Quick-upgrade max PI", None, "performance index", "maxPi"),
    _f("max_class", "Quick-upgrade max class", None, "performance index", "maxCls"),
    _f("drive", "Drivetrain", None, "drivetrain", "drive"),
    _f("placement", "Engine placement", None, "drivetrain", "placement"),
    _f("gears", "Gears", None, "drivetrain", "gears"),
    _f("engine", "Engine", None, "engine", "engine"),
    _f("engine_game_name", "Engine (game name)", None, "engine", "engineInfo.gameName"),
    _f("engine_family", "Engine family", None, "engine", "engineInfo.family"),
    _f("engine_layout", "Layout", None, "engine", "engineInfo.layout"),
    _f("aspiration", "Aspiration", None, "engine", "aspiration"),
    _f("cylinders", "Cylinders", None, "engine", "cylinders"),
    _f("displacement_l", "Displacement", "L", "engine", "displacementL"),
    _f("engine_diesel", "Diesel", None, "engine", "engineInfo.diesel"),
    _f("ev", "Electric", None, "engine", "ev"),
    _f("engine_from", "Engine shared with", None, "engine", "engineInfo.from"),
    _f("power_hp", "Power", "hp", "output", "hp"),
    _f("power_kw", "Power", "kW", "output", "kw"),
    _f("power_rpm", "Peak power at", "rpm", "output", "hpRpm"),
    _f("torque_nm", "Torque", "N·m", "output", "nm"),
    _f("torque_lbft", "Torque", "lb-ft", "output", "lbft"),
    _f("torque_rpm", "Peak torque at", "rpm", "output", "nmRpm"),
    _f("redline_rpm", "Redline", "rpm", "output", "redline"),
    _f("mass_kg", "Weight", "kg", "mass", "kg"),
    _f("mass_lb", "Weight", "lb", "mass", "lb"),
    _f("front_pct", "Front weight", "%", "mass", "frontPct"),
    _f("kg_per_hp", "Weight per power", "kg/hp", "mass", "pwrKgPerHp", "source_derived"),
    _f("top_kph", "Top speed", "km/h", "performance", "topKph"),
    _f("top_mph", "Top speed", "mph", "performance", "topMph"),
    _f("t0_60_s", "0-60 mph", "s", "performance", "t60", "source_estimate"),
    _f("t0_100_s", "0-100 mph", "s", "performance", "t100", "source_estimate"),
    _f("accel_source", "Acceleration figures from", None, "performance", "accelSource", "source_estimate"),
    _f("qm_s", "Quarter mile", "s", "performance", "qmTime", "source_estimate"),
    _f("qm_mph", "Quarter mile trap speed", "mph", "performance", "qmMph", "source_estimate"),
    _f("brake_60_m", "Braking 60-0 mph", "m", "performance", "b60m", "source_estimate"),
    _f("brake_60_ft", "Braking 60-0 mph", "ft", "performance", "b60ft", "source_estimate"),
    _f("brake_100_m", "Braking 100-0 mph", "m", "performance", "b100m", "source_estimate"),
    _f("brake_100_ft", "Braking 100-0 mph", "ft", "performance", "b100ft", "source_estimate"),
    _f("lat_g_60", "Lateral grip at 60 mph", "g", "performance", "lat60", "game_or_source_sim"),
    _f("lat_g_120", "Lateral grip at 120 mph", "g", "performance", "lat120", "game_or_source_sim"),
    _f("r_speed", "Speed rating", "0-10", "ratings", "ratings.speed"),
    _f("r_handling", "Handling rating", "0-10", "ratings", "ratings.handling"),
    _f("r_accel", "Acceleration rating", "0-10", "ratings", "ratings.accel"),
    _f("r_launch", "Launch rating", "0-10", "ratings", "ratings.launch"),
    _f("r_braking", "Braking rating", "0-10", "ratings", "ratings.braking"),
    _f("r_offroad", "Offroad rating", "0-10", "ratings", "ratings.offroad"),
    _f("tire_front", "Front tyre", None, "tyres", "tires.front"),
    _f("tire_rear", "Rear tyre", None, "tyres", "tires.rear"),
    _f("unobtainable", "Unobtainable", None, "availability", "flags.unobtainable"),
    _f("autoshow", "In the Autoshow", None, "availability", "flags.autoshow"),
    _f("wheelspin", "From Wheelspins", None, "availability", "flags.wheelspin"),
    _f("dlc", "DLC", None, "availability", "flags.dlc"),
    _f("barn_find", "Barn find", None, "availability", "flags.barnFind"),
    _f("treasure", "Treasure car", None, "availability", "flags.treasure"),
    _f("reward", "Reward car", None, "availability", "flags.reward"),
]

# Stored as 0/1; the API returns them as booleans. "diesel" is the engine-swap column.
BOOL_COLUMNS = {
    "ev",
    "engine_diesel",
    "diesel",
    "unobtainable",
    "autoshow",
    "wheelspin",
    "barn_find",
    "treasure",
    "reward",
}


def fields_payload() -> dict[str, Any]:
    return {"fields": [asdict(f) for f in FIELDS], "statuses": STATUS_TEXT}
