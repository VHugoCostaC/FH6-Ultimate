"""A capture session: reads packets for one build and summarises what the game reports.

The part list is the user's declaration (the build in FH6 Ultimate); the PI is what the game sends. Packets sent while not
driving (IsRaceOn = 0) are counted but not used.
"""

from __future__ import annotations

import threading
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fh6.telemetry.packet import Packet, PacketError, check_layout, parse

STABLE_PACKETS = (
    60  # about one second at 60 fps: the PI must read the same for at least this many driving packets
)


@dataclass
class Expected:
    car_id: int
    drive: str | None  # expected drivetrain after conversions, when known
    cylinders: int | None  # stock cylinder count when no engine/motor swap is chosen, else None (not known)


@dataclass
class CaptureSession:
    build_id: int
    parts_sha1: str
    expected: Expected
    port: int
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    packets: int = 0
    driving_packets: int = 0
    bad_packets: int = 0
    sizes: Counter[int] = field(default_factory=Counter)
    identity: Counter[tuple[int, int, int, int, int, int]] = field(default_factory=Counter)
    peak_power_w: float | None = None
    peak_power_rpm: float | None = None
    peak_torque_nm: float | None = None
    peak_torque_rpm: float | None = None
    engine_max_rpm: float | None = None
    max_accel: int = 0
    first_packet: bytes | None = None
    raw: list[bytes] = field(default_factory=list)
    keep_raw: int = 600
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def feed(self, data: bytes) -> None:
        with self._lock:
            self.packets += 1
            self.sizes[len(data)] += 1
            if len(self.raw) < self.keep_raw:
                self.raw.append(data)
            try:
                p = parse(data)
            except PacketError:
                self.bad_packets += 1
                return
            if self.first_packet is None:
                self.first_packet = data
            if not p.driving:
                return
            self.driving_packets += 1
            self._observe(p)

    def _observe(self, p: Packet) -> None:
        v = p.values
        self.identity[
            (
                v["CarOrdinal"],
                v["CarClass"],
                v["CarPerformanceIndex"],
                v["DrivetrainType"],
                v["NumCylinders"],
                v["CarGroup"],
            )
        ] += 1
        self.engine_max_rpm = v["EngineMaxRpm"]
        self.max_accel = max(self.max_accel, v["Accel"])
        if self.peak_power_w is None or v["Power"] > self.peak_power_w:
            self.peak_power_w, self.peak_power_rpm = v["Power"], v["CurrentEngineRpm"]
        if self.peak_torque_nm is None or v["Torque"] > self.peak_torque_nm:
            self.peak_torque_nm, self.peak_torque_rpm = v["Torque"], v["CurrentEngineRpm"]

    def summary(self) -> dict[str, Any]:
        with self._lock:
            ident = self.identity.most_common()
            main = ident[0] if ident else None
            car = None
            if main:
                (ordinal, cls, pi, drive, cyl, group), n = main
                from fh6.telemetry.packet import CLASS_CODES, DRIVETRAINS

                car = {
                    "car_ordinal": ordinal,
                    "class_index": cls,
                    "class_code": CLASS_CODES[cls] if 0 <= cls < len(CLASS_CODES) else None,
                    "pi": pi,
                    "drivetrain": DRIVETRAINS.get(drive),
                    "num_cylinders": cyl,
                    "car_group": group,
                    "packets": n,
                }
            checks = self._checks(car, len(ident))
            layout = check_layout(parse(self.first_packet)) if self.first_packet else []
            return {
                "build_id": self.build_id,
                "parts_sha1": self.parts_sha1,
                "port": self.port,
                "started_at": self.started_at,
                "packets": self.packets,
                "driving_packets": self.driving_packets,
                "bad_packets": self.bad_packets,
                "sizes": dict(self.sizes),
                "car": car,
                "identities_seen": len(ident),
                "peaks": {
                    "power_kw": None if self.peak_power_w is None else self.peak_power_w / 1000,
                    "power_rpm": self.peak_power_rpm,
                    "torque_nm": self.peak_torque_nm,
                    "torque_rpm": self.peak_torque_rpm,
                    "engine_max_rpm": self.engine_max_rpm,
                    "full_throttle_seen": self.max_accel >= 250,
                },
                "checks": checks,
                "layout": layout,
                "can_save": all(c["ok"] for c in checks if c["level"] == "block"),
                "needs_confirmation": [
                    c["check"] for c in checks if c["level"] == "confirm" and c["ok"] is False
                ],
            }

    def _checks(self, car: dict[str, Any] | None, n_ident: int) -> list[dict[str, Any]]:
        e = self.expected

        def c(name: str, level: str, ok: bool | None, detail: str) -> dict[str, Any]:
            return {"check": name, "level": level, "ok": ok, "detail": detail}

        if car is None:
            return [
                c(
                    "driving packets received",
                    "block",
                    False,
                    "No packets while driving yet. Drive the car in game.",
                )
            ]
        out = [
            c("driving packets received", "block", True, f"{self.driving_packets} packets"),
            c("PI stable", "block", car["packets"] >= STABLE_PACKETS and n_ident == 1,
              f"PI {car['pi']} in {car['packets']} packets" + (
                  "" if n_ident == 1 else f"; {n_ident} different cars/PIs seen — restart the capture with one car")),
            c("car id", "confirm", car["car_ordinal"] == e.car_id,
              f"game CarOrdinal {car['car_ordinal']}, build car {e.car_id}. That these ids are the same is a hypothesis; "
              "if they differ, confirm the car in game is the right one."),
        ]  # fmt: skip
        if e.drive is not None:
            out.append(
                c(
                    "drivetrain",
                    "confirm",
                    car["drivetrain"] == e.drive,
                    f"game {car['drivetrain']}, build {e.drive}",
                )
            )
        if e.cylinders is not None:
            out.append(
                c("cylinders", "confirm", car["num_cylinders"] == e.cylinders,
                  f"game {car['num_cylinders']}, build {e.cylinders}")
            )  # fmt: skip
        return out
