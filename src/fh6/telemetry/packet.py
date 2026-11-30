"""FH6 Data Out packet parser.

Field list, order and types: official article "Forza Horizon 6 Data Out Documentation" (support.forza.net article
51744149102611, read 2026-11-30). The article states a total of 324 bytes, but its fields add up to 323. It does not state
the byte order. Checked on real packets on Hugo's PC (2026-11-30, one car): packets are 324 bytes, little-endian, and the
fields sit at the documented offsets starting at byte 0 (the 324th byte is unlisted and ignored). `check_layout()` keeps
checking every capture's first packet in case a game update changes the format.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any

FIELDS: list[tuple[str, str]] = [
    ("IsRaceOn", "i"), ("TimestampMS", "I"),
    ("EngineMaxRpm", "f"), ("EngineIdleRpm", "f"), ("CurrentEngineRpm", "f"),
    ("AccelerationX", "f"), ("AccelerationY", "f"), ("AccelerationZ", "f"),
    ("VelocityX", "f"), ("VelocityY", "f"), ("VelocityZ", "f"),
    ("AngularVelocityX", "f"), ("AngularVelocityY", "f"), ("AngularVelocityZ", "f"),
    ("Yaw", "f"), ("Pitch", "f"), ("Roll", "f"),
    ("NormalizedSuspensionTravelFrontLeft", "f"), ("NormalizedSuspensionTravelFrontRight", "f"),
    ("NormalizedSuspensionTravelRearLeft", "f"), ("NormalizedSuspensionTravelRearRight", "f"),
    ("TireSlipRatioFrontLeft", "f"), ("TireSlipRatioFrontRight", "f"),
    ("TireSlipRatioRearLeft", "f"), ("TireSlipRatioRearRight", "f"),
    ("WheelRotationSpeedFrontLeft", "f"), ("WheelRotationSpeedFrontRight", "f"),
    ("WheelRotationSpeedRearLeft", "f"), ("WheelRotationSpeedRearRight", "f"),
    ("WheelOnRumbleStripFrontLeft", "i"), ("WheelOnRumbleStripFrontRight", "i"),
    ("WheelOnRumbleStripRearLeft", "i"), ("WheelOnRumbleStripRearRight", "i"),
    ("WheelInPuddleFrontLeft", "i"), ("WheelInPuddleFrontRight", "i"),
    ("WheelInPuddleRearLeft", "i"), ("WheelInPuddleRearRight", "i"),
    ("SurfaceRumbleFrontLeft", "f"), ("SurfaceRumbleFrontRight", "f"),
    ("SurfaceRumbleRearLeft", "f"), ("SurfaceRumbleRearRight", "f"),
    ("TireSlipAngleFrontLeft", "f"), ("TireSlipAngleFrontRight", "f"),
    ("TireSlipAngleRearLeft", "f"), ("TireSlipAngleRearRight", "f"),
    ("TireCombinedSlipFrontLeft", "f"), ("TireCombinedSlipFrontRight", "f"),
    ("TireCombinedSlipRearLeft", "f"), ("TireCombinedSlipRearRight", "f"),
    ("SuspensionTravelMetersFrontLeft", "f"), ("SuspensionTravelMetersFrontRight", "f"),
    ("SuspensionTravelMetersRearLeft", "f"), ("SuspensionTravelMetersRearRight", "f"),
    ("CarOrdinal", "i"), ("CarClass", "i"), ("CarPerformanceIndex", "i"),
    ("DrivetrainType", "i"), ("NumCylinders", "i"), ("CarGroup", "I"),
    ("SmashableVelDiff", "f"), ("SmashableMass", "f"),
    ("PositionX", "f"), ("PositionY", "f"), ("PositionZ", "f"),
    ("Speed", "f"), ("Power", "f"), ("Torque", "f"),
    ("TireTempFrontLeft", "f"), ("TireTempFrontRight", "f"), ("TireTempRearLeft", "f"), ("TireTempRearRight", "f"),
    ("Boost", "f"), ("Fuel", "f"), ("DistanceTraveled", "f"),
    ("BestLap", "f"), ("LastLap", "f"), ("CurrentLap", "f"), ("CurrentRaceTime", "f"),
    ("LapNumber", "H"), ("RacePosition", "B"),
    ("Accel", "B"), ("Brake", "B"), ("Clutch", "B"), ("HandBrake", "B"), ("Gear", "B"),
    ("Steer", "b"), ("NormalizedDrivingLine", "b"), ("NormalizedAIBrakeDifference", "b"),
]  # fmt: skip

FORMAT = "<" + "".join(t for _, t in FIELDS)
LISTED_SIZE = struct.calcsize(FORMAT)  # 323
STATED_SIZE = 324
NAMES = [n for n, _ in FIELDS]
OFFSETS: dict[str, int] = {}
_o = 0
for _n, _t in FIELDS:
    OFFSETS[_n] = _o
    _o += struct.calcsize("<" + _t)

CLASS_CODES = ["D", "C", "B", "A", "S1", "S2", "R", "X"]  # CarClass 0..7, per the article
DRIVETRAINS = {0: "FWD", 1: "RWD", 2: "AWD"}


class PacketError(ValueError):
    pass


@dataclass(frozen=True)
class Packet:
    values: dict[str, Any]
    size: int

    def __getitem__(self, k: str) -> Any:
        return self.values[k]

    @property
    def driving(self) -> bool:
        return bool(self.values["IsRaceOn"])

    @property
    def class_code(self) -> str | None:
        c = self.values["CarClass"]
        return CLASS_CODES[c] if 0 <= c < len(CLASS_CODES) else None

    @property
    def drivetrain(self) -> str | None:
        return DRIVETRAINS.get(self.values["DrivetrainType"])


def parse(data: bytes) -> Packet:
    if len(data) < LISTED_SIZE:
        raise PacketError(f"packet has {len(data)} bytes; the documented fields need {LISTED_SIZE}")
    values = dict(zip(NAMES, struct.unpack_from(FORMAT, data, 0), strict=True))
    return Packet(values, len(data))


def check_layout(p: Packet) -> list[dict[str, Any]]:
    """Plausibility checks of a real packet against the documented layout. Used to confirm the parser (doc 09 §2)."""
    v = p.values

    def chk(name: str, ok: bool, detail: str) -> dict[str, Any]:
        return {"check": name, "ok": ok, "detail": detail}

    return [
        chk("size", p.size == STATED_SIZE, f"{p.size} bytes (article: {STATED_SIZE}; listed fields: {LISTED_SIZE})"),
        chk("IsRaceOn is 0 or 1", v["IsRaceOn"] in (0, 1), str(v["IsRaceOn"])),
        chk("PI in 100-999", 100 <= v["CarPerformanceIndex"] <= 999, str(v["CarPerformanceIndex"])),
        chk("CarClass in 0-7", 0 <= v["CarClass"] <= 7, str(v["CarClass"])),
        chk("class matches PI band", _class_fits(v["CarClass"], v["CarPerformanceIndex"]),
            f"class {v['CarClass']}, PI {v['CarPerformanceIndex']}"),
        chk("DrivetrainType in 0-2", v["DrivetrainType"] in DRIVETRAINS, str(v["DrivetrainType"])),
        chk("NumCylinders in 0-16", 0 <= v["NumCylinders"] <= 16, str(v["NumCylinders"])),
        chk("rpm plausible", 0 <= v["EngineIdleRpm"] <= v["EngineMaxRpm"] <= 30000,
            f"idle {v['EngineIdleRpm']:.0f}, max {v['EngineMaxRpm']:.0f}"),
        chk("Fuel in 0-1", 0.0 <= v["Fuel"] <= 1.0, f"{v['Fuel']:.3f}"),
        chk("Gear in 0-11", 0 <= v["Gear"] <= 11, str(v["Gear"])),
    ]  # fmt: skip


# Class bands per the source's class table (doc 01 §2.3): D<=400, C<=500, ... R<=998, X=999.
_BANDS = [400, 500, 600, 700, 800, 900, 998, 999]


def _class_fits(cls: int, pi: int) -> bool:
    if not 0 <= cls < len(_BANDS):
        return False
    low = _BANDS[cls - 1] + 1 if cls > 0 else 100
    return low <= pi <= _BANDS[cls]


def build(values: dict[str, Any], size: int = STATED_SIZE) -> bytes:
    """Encode a packet in the documented layout (for tests and the simulator). Missing fields are 0."""
    data = struct.pack(FORMAT, *(values.get(n, 0) for n in NAMES))
    return data + b"\x00" * max(0, size - LISTED_SIZE)
