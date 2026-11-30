"""`fh6 telemetry record` and `inspect`: record real packets and check them against the documented layout."""

from __future__ import annotations

import time
from collections import Counter
from pathlib import Path
from typing import Any

from fh6.telemetry import rawfile
from fh6.telemetry.listener import Listener
from fh6.telemetry.packet import LISTED_SIZE, OFFSETS, STATED_SIZE, PacketError, check_layout, parse


def record(port: int, seconds: float, out: Path, limit: int = 20000) -> int:
    packets: list[bytes] = []

    def keep(data: bytes) -> None:
        if len(packets) < limit:
            packets.append(data)

    listener = Listener(port, keep)
    try:
        end = time.monotonic() + seconds
        while time.monotonic() < end and len(packets) < limit:
            time.sleep(0.1)
    finally:
        listener.close()
    return rawfile.write(out, packets)


def inspect(path: Path) -> dict[str, Any]:
    sizes: Counter[int] = Counter()
    driving = bad = 0
    first: Any = None
    idents: Counter[tuple[int, int, int, int, int]] = Counter()
    peak_kw = peak_nm = 0.0
    for data in rawfile.read(path):
        sizes[len(data)] += 1
        try:
            p = parse(data)
        except PacketError:
            bad += 1
            continue
        if not p.driving:
            continue
        driving += 1
        first = first or p
        v = p.values
        idents[
            (v["CarOrdinal"], v["CarClass"], v["CarPerformanceIndex"], v["DrivetrainType"], v["NumCylinders"])
        ] += 1
        peak_kw = max(peak_kw, v["Power"] / 1000)
        peak_nm = max(peak_nm, v["Torque"])
    return {
        "packets": sum(sizes.values()),
        "sizes": dict(sizes),
        "driving_packets": driving,
        "unparseable": bad,
        "layout_checks": check_layout(first) if first else [],
        "identities": [
            {"car_ordinal": k[0], "class_index": k[1], "pi": k[2], "drivetrain_type": k[3], "cylinders": k[4], "packets": n}
            for k, n in idents.most_common()
        ],
        "peak_power_kw": peak_kw,
        "peak_torque_nm": peak_nm,
        "documented": {"stated_size": STATED_SIZE, "listed_size": LISTED_SIZE, "offsets": {
            k: OFFSETS[k] for k in ("CarOrdinal", "CarClass", "CarPerformanceIndex", "Power", "Torque")}},
    }  # fmt: skip
