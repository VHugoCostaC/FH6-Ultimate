"""`fh6 optimize bench`: run the optimizer on every car of the local database and report timings per class.

This is how the Phase 5 exit criterion ("timings documented per class") is measured on the real data, which is not in
the repository. It writes data/reports/optimizer_bench_<time>.md and .json.
"""

from __future__ import annotations

import json
import sqlite3
import statistics
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fh6.engine.model import BuildSpec
from fh6.engine.pi_estimate import model_for
from fh6.engine.repo import load_tree
from fh6.optimize.run import Request, RequestError, optimize


def bench(
    conn: sqlite3.Connection,
    objective: str,
    budget_cr: float | None,
    vary: list[str],
    node_limit: int,
    limit_cars: int | None = None,
) -> list[dict[str, Any]]:
    classes = [(r[0], r[1]) for r in conn.execute("SELECT code, max_pi FROM car_class")]
    ids = [r[0] for r in conn.execute("SELECT id FROM car ORDER BY id")][:limit_cars]
    model = model_for(conn)
    rows: list[dict[str, Any]] = []
    for car_id in ids:
        tree = load_tree(conn, car_id)
        if tree is None:
            continue
        kinds = [k for k in vary if tree.conversions.get(k)]
        req = Request(
            objective, BuildSpec(car_id), vary_conversions=kinds, budget_cr=budget_cr, node_limit=node_limit
        )
        t0 = time.perf_counter()
        row: dict[str, Any] = {"car_id": car_id, "name": tree.car.name, "class": tree.car.class_code}
        try:
            out = optimize(tree, req, {}, classes, model)
        except RequestError as e:
            row.update(status="NOT_RUN", reason=str(e), seconds=round(time.perf_counter() - t0, 3))
            rows.append(row)
            continue
        statuses = {r["status"] for r in out["runs"]}
        row.update(
            status="EXHAUSTIVE" if statuses == {"EXHAUSTIVE"} else "INCOMPLETE",
            seconds=out["seconds"],
            nodes=sum(r["stats"]["nodes"] for r in out["runs"]),
            free_slots=len(out["scope"]["free_slots"]),
            conversion_sets=out["scope"]["conversion_sets"],
            not_evaluated=len(out["scope"]["not_evaluated"]),
            rules_agree=out["rules_agree_on_best"],
        )
        rows.append(row)
    return rows


def summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by[r["class"] or "?"].append(r)
    out = []
    for cls, rs in sorted(by.items()):
        ran = [r for r in rs if r["status"] != "NOT_RUN"]
        secs = sorted(r["seconds"] for r in ran)
        out.append(
            {
                "class": cls,
                "cars": len(rs),
                "exhaustive": sum(r["status"] == "EXHAUSTIVE" for r in rs),
                "incomplete": sum(r["status"] == "INCOMPLETE" for r in rs),
                "not_run": len(rs) - len(ran),
                "median_s": round(statistics.median(secs), 3) if secs else None,
                "max_s": max(secs) if secs else None,
                "rules_disagree": sum(r.get("rules_agree") is False for r in ran),
            }
        )
    return out


def write_report(out_dir: Path, params: dict[str, Any], rows: list[dict[str, Any]]) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    summ = summary(rows)
    (out_dir / f"optimizer_bench_{stamp}.json").write_text(
        json.dumps({"params": params, "summary": summ, "cars": rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    lines = [
        f"# Optimizer benchmark {stamp} (UTC)",
        "",
        f"Parameters: `{json.dumps(params)}`",
        "",
        "| Class | Cars | Exhaustive | Incomplete | Not run | Median s | Max s | Rules disagree on best |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {s['class']} | {s['cars']} | {s['exhaustive']} | {s['incomplete']} | {s['not_run']} | {s['median_s']} | "
        f"{s['max_s']} | {s['rules_disagree']} |"
        for s in summ
    ]
    slow = sorted((r for r in rows if r["status"] != "NOT_RUN"), key=lambda r: -r["seconds"])[:10]
    lines += ["", "Slowest cars:", ""]
    lines += [
        f"- {r['car_id']} {r['name']}: {r['seconds']} s, {r.get('nodes')} nodes, {r['status']}" for r in slow
    ]
    not_run = [r for r in rows if r["status"] == "NOT_RUN"]
    if not_run:
        lines += ["", "Not run:", ""] + [f"- {r['car_id']} {r['name']}: {r['reason']}" for r in not_run]
    path = out_dir / f"optimizer_bench_{stamp}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
