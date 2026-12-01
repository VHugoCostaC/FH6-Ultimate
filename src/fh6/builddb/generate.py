"""Fill the build database.

`generate` runs the build recommender (fh6.optimize) for every car and every class cap at or above the car's stock PI,
and stores each distinct result as one row. `refresh_saved` mirrors the user's saved builds into the same table.

Every row is computed by the same engine as the build calculator: cost, weight, power and torque with their status,
PI as MEASURED / STOCK / ESTIMATED / UNKNOWN. Nothing that the engine does not model for a modified build is stored.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fh6.engine import effects
from fh6.engine.fingerprint import fingerprint
from fh6.engine.model import BuildSpec, CarTree
from fh6.engine.pi import build_pi
from fh6.engine.pi_estimate import Model, model_for
from fh6.engine.repo import load_tree
from fh6.engine.resolve import Resolved, resolve
from fh6.optimize.run import VERSION, Request, RequestError, optimize

COLUMNS = [
    "run_id", "source", "build_id", "name", "car_id", "objective", "rule", "target_class", "rank", "search_status",
    "fingerprint", "spec_json", "changes_json", "upgrade_count", "pi", "pi_low", "pi_high", "pi_status", "class_code",
    "cost_cr", "cost_status", "mass_kg", "mass_status", "power_kw", "power_kw_low", "power_kw_high", "power_status",
    "torque_nm", "torque_nm_low", "torque_nm_high", "torque_status", "drive", "engine", "aspiration", "tire_compound",
    "displacement_l",
]  # fmt: skip
_DRIVES = ("AWD", "RWD", "FWD")
_COMPOUND = re.compile(r"compound", re.I)


@dataclass
class Params:
    objective: str = "max_power_to_weight"
    top_k: int = 3
    vary: list[str] = field(default_factory=lambda: ["aspiration", "drivetrain"])
    node_limit: int = 300_000
    classes: list[str] | None = None  # None = every class at or above the car's stock PI
    car_ids: list[int] | None = None
    jobs: int = 1


def _swap_drive(name: str, stock: str | None) -> str | None:
    """The drivetrain a swap gives, read from its name (e.g. 'AWD Swap'); None when the name does not say."""
    found = [d for d in _DRIVES if re.search(rf"\b{d}\b", name, re.I)]
    return found[0] if len(found) == 1 else None if found else stock


def build_row(
    tree: CarTree,
    r: Resolved,
    spec: BuildSpec,
    car_info: dict[str, Any],
    classes: list[tuple[str, int]],
    model: Model | None,
    measured_pi: int | None,
) -> dict[str, Any]:
    """One build-database row for a resolved build. Only engine-modelled values are filled."""
    mass = effects.mass(tree, r)
    out = effects.output(tree, r)
    cost = effects.cost(r)
    pi = build_pi(
        tree,
        r,
        {"value": measured_pi, "method": "in game"} if measured_pi is not None else None,
        classes,
        model,
        mass.value,
    )
    changed_conv = {k: c for k, c in r.conversions.items() if not c.is_stock}
    changes = [{"what": f"{k} conversion", "name": c.name} for k, c in changed_conv.items()] + [
        {"what": t, "name": o.name} for t, o in r.choices.items() if not o.is_stock
    ]
    drive = car_info.get("drive")
    if "drivetrain" in changed_conv:
        drive = _swap_drive(changed_conv["drivetrain"].name, None) or changed_conv["drivetrain"].name
    compound = next((o.name for t, o in r.choices.items() if _COMPOUND.search(t)), None)
    engine_changed = any(k in changed_conv for k in ("engine", "motor"))

    def fig(f: effects.Figure) -> tuple[float | None, float | None, float | None, str]:
        return f.value, f.low, f.high, f.status

    pw, pw_lo, pw_hi, pw_s = fig(out["power_kw"])
    tq, tq_lo, tq_hi, tq_s = fig(out["torque_nm"])
    return {
        "fingerprint": fingerprint(tree.car.car_id, r),
        "spec_json": json.dumps(
            {"car_id": spec.car_id, "conversions": spec.conversions, "parts": spec.parts}
        ),
        "changes_json": json.dumps(changes),
        "upgrade_count": len(changes),
        "pi": pi.pi,
        "pi_low": pi.low,
        "pi_high": pi.high,
        "pi_status": pi.status,
        "class_code": pi.class_code,
        "cost_cr": cost.value,
        "cost_status": cost.status,
        "mass_kg": mass.value,
        "mass_status": mass.status,
        "power_kw": pw,
        "power_kw_low": pw_lo,
        "power_kw_high": pw_hi,
        "power_status": pw_s,
        "torque_nm": tq,
        "torque_nm_low": tq_lo,
        "torque_nm_high": tq_hi,
        "torque_status": tq_s,
        "drive": drive,
        "engine": changed_conv["engine"].name if "engine" in changed_conv else None,
        "aspiration": changed_conv["aspiration"].name if "aspiration" in changed_conv else None,
        "tire_compound": compound,
        "displacement_l": None if engine_changed else car_info.get("displacement_l"),
    }


def _measured(conn: sqlite3.Connection, car_id: int | None = None) -> dict[str, int]:
    sql = (
        "SELECT o.parts_sha1, o.value FROM observation o JOIN build b ON b.id = o.build_id WHERE o.metric = 'pi'"
        + (" AND b.car_id = ?" if car_id is not None else "")
        + " ORDER BY o.observed_at, o.id"
    )
    return {
        sha: int(v) for sha, v in conn.execute(sql, () if car_id is None else (car_id,))
    }  # later rows win


def _classes(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    return [(r[0], r[1]) for r in conn.execute("SELECT code, max_pi FROM car_class ORDER BY max_pi")]


def _car_info(conn: sqlite3.Connection, car_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT drive, displacement_l FROM car WHERE id = ?", (car_id,)).fetchone()
    return dict(row) if row else {}


def car_rows(
    conn: sqlite3.Connection, car_id: int, p: Params, model: Model | None
) -> tuple[list[dict[str, Any]], str]:
    """Rows for one car, and its status: EXHAUSTIVE, INCOMPLETE (a search hit its node limit) or NOT_RUN."""
    tree = load_tree(conn, car_id)
    if tree is None or tree.car.pi is None:
        return [], "NOT_RUN"
    classes = _classes(conn)
    caps = [(c, m) for c, m in classes if m >= tree.car.pi and (p.classes is None or c in p.classes)]
    measured = _measured(conn, car_id)
    info = _car_info(conn, car_id)
    kinds = [k for k in p.vary if tree.conversions.get(k)]
    seen: dict[str, dict[str, Any]] = {}
    status = "EXHAUSTIVE"
    for code, cap in caps:
        req = Request(
            p.objective,
            BuildSpec(car_id),
            vary_conversions=kinds,
            pi_limit=cap,
            top_k=p.top_k,
            node_limit=p.node_limit,
        )
        try:
            out = optimize(tree, req, measured, classes, model)
        except RequestError:
            return [], "NOT_RUN"
        for run in out["runs"]:
            if run["status"] != "EXHAUSTIVE":
                status = "INCOMPLETE"
            for res in run["results"]:
                fp = res["fingerprint"]
                if fp in seen:
                    if seen[fp]["rule"] not in (None, run["rule"]):
                        seen[fp]["rule"] = None  # found under both torque-gain rules
                    continue
                s = res["spec"]
                spec = BuildSpec(car_id, dict(s["conversions"]), dict(s["parts"]))
                r = resolve(tree, spec)
                row = build_row(tree, r, spec, info, classes, model, measured.get(fp))
                row.update(
                    source="recommender",
                    build_id=None,
                    name=None,
                    car_id=car_id,
                    objective=p.objective,
                    rule=run["rule"],
                    target_class=code,
                    rank=res["rank"],
                    search_status=run["status"],
                )
                seen[fp] = row
    return list(seen.values()), status


def _worker(db: str, car_ids: list[int], p: dict[str, Any]) -> list[tuple[int, list[dict[str, Any]], str]]:
    from fh6.db import connect

    params = Params(**p)
    with connect(Path(db)) as conn:
        model = model_for(conn)
        return [(cid, *car_rows(conn, cid, params, model)) for cid in car_ids]


def _insert(conn: sqlite3.Connection, rows: Iterable[dict[str, Any]], run_id: int | None) -> int:
    n = 0
    sql = f"INSERT INTO build_db ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})"
    for row in rows:
        conn.execute(sql, [run_id if c == "run_id" else row.get(c) for c in COLUMNS])
        n += 1
    return n


def generate(
    conn: sqlite3.Connection,
    db_path: Path,
    p: Params,
    progress: Callable[[int, int, float], None] | None = None,
) -> dict[str, Any]:
    """Replace the recommender rows with a fresh run. Returns the run summary."""
    started = datetime.now(UTC).isoformat(timespec="seconds")
    ids = p.car_ids or [r[0] for r in conn.execute("SELECT id FROM car ORDER BY id")]
    params = asdict(p)
    params.pop("car_ids")
    params.pop("jobs")
    run_id = conn.execute(
        "INSERT INTO build_db_run (started_at, optimizer_version, params_json) VALUES (?, ?, ?)",
        (started, VERSION, json.dumps({**params, "cars": len(ids)})),
    ).lastrowid
    conn.commit()
    t0 = time.perf_counter()
    results: list[tuple[int, list[dict[str, Any]], str]] = []
    if p.jobs <= 1:
        model = model_for(conn)
        for i, cid in enumerate(ids, 1):
            results.append((cid, *car_rows(conn, cid, p, model)))
            if progress:
                progress(i, len(ids), time.perf_counter() - t0)
    else:
        chunks = [ids[i : i + 8] for i in range(0, len(ids), 8)]
        done = 0
        with ProcessPoolExecutor(max_workers=p.jobs) as ex:
            futs = [
                ex.submit(_worker, str(db_path), c, params | {"car_ids": None, "jobs": 1}) for c in chunks
            ]
            for f in as_completed(futs):
                part = f.result()
                results.extend(part)
                done += len(part)
                if progress:
                    progress(done, len(ids), time.perf_counter() - t0)
    with conn:
        if p.car_ids:
            conn.executemany(
                "DELETE FROM build_db WHERE source = 'recommender' AND car_id = ?", [(c,) for c in p.car_ids]
            )
        else:
            conn.execute("DELETE FROM build_db WHERE source = 'recommender'")
        n = _insert(conn, (row for _, rows, _ in sorted(results, key=lambda x: x[0]) for row in rows), run_id)
        summary = {
            "run_id": run_id,
            "cars": len(ids),
            "rows": n,
            "incomplete": sum(s == "INCOMPLETE" for _, _, s in results),
            "not_run": sum(s == "NOT_RUN" for _, _, s in results),
            "seconds": round(time.perf_counter() - t0, 1),
        }
        conn.execute(
            "UPDATE build_db_run SET finished_at = ?, cars = ?, rows = ?, incomplete = ?, not_run = ? WHERE id = ?",
            (
                datetime.now(UTC).isoformat(timespec="seconds"),
                summary["cars"],
                n,
                summary["incomplete"],
                summary["not_run"],
                run_id,
            ),
        )
    return summary


def default_jobs() -> int:
    return max(1, (os.cpu_count() or 2) - 1)


def refresh_saved(conn: sqlite3.Connection) -> int:
    """Mirror the user's saved builds into the build database (cheap: a few builds). Returns the number of rows."""
    from fh6.api.builds import _spec_from_saved  # the saved-build reader lives with the builds API

    classes = _classes(conn)
    model = model_for(conn)
    measured = _measured(conn)
    rows: list[dict[str, Any]] = []
    trees: dict[int, CarTree | None] = {}
    for (build_id,) in conn.execute("SELECT id FROM build ORDER BY id").fetchall():
        b, spec, missing = _spec_from_saved(conn, build_id)
        if missing:
            continue
        tree = trees.setdefault(spec.car_id, load_tree(conn, spec.car_id))
        if tree is None:
            continue
        r = resolve(tree, spec)
        if not r.valid:
            continue
        fp = fingerprint(spec.car_id, r)
        row = build_row(tree, r, spec, _car_info(conn, spec.car_id), classes, model, measured.get(fp))
        row.update(source="saved", build_id=build_id, name=b["name"], car_id=spec.car_id)
        rows.append(row)
    with conn:
        conn.execute("DELETE FROM build_db WHERE source = 'saved'")
        return _insert(conn, rows, None)
