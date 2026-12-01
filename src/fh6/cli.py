"""Command line: `fh6 data fetch|validate|import|status`, `fh6 telemetry record|inspect`, `fh6 optimize bench`, `fh6 builds generate` and
`fh6 serve`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fh6 import __version__
from fh6.config import get_paths


def _cmd_fetch(args: argparse.Namespace) -> int:
    from fh6.pipeline.runs import run_fetch

    paths = get_paths()
    raw_file, manifest = run_fetch(paths)
    print(f"Downloaded {manifest.file_bytes:,} bytes -> {raw_file}")
    print(f"sha256 {manifest.sha256}")
    if not args.validate:
        return 0
    if args.import_:
        return _import(raw_file)
    return _validate(raw_file)


def _validate(raw_file: Path) -> int:
    from fh6.pipeline.runs import run_validate

    out = run_validate(get_paths(), raw_file)
    c = out.result.issues.counts()
    print(
        f"Validation #{out.validation_no} (import run #{out.run_id}): {out.result.issues.status} "
        f"({c['error']} errors, {c['warning']} warnings, {c['info']} info)"
    )
    print(f"Report: {out.report_md}")
    return 1 if out.result.issues.status == "failed" else 0


def _import(raw_file: Path) -> int:
    from fh6.pipeline.runs import ImportRefused, run_import

    try:
        out = run_import(get_paths(), raw_file)
    except ImportRefused as e:
        print(str(e), file=sys.stderr)
        return 1
    v = out.validation
    c = v.result.issues.counts()
    print(
        f"Validation #{v.validation_no} (import run #{v.run_id}): {v.result.issues.status} "
        f"({c['error']} errors, {c['warning']} warnings, {c['info']} info)"
    )
    print(f"Report: {v.report_md}")
    n = out.counts
    print(
        f"Imported {n['cars']} cars, {n['classes']} classes, {n['engine_swaps']} engine swaps, "
        f"{n['curve_points']} torque-curve points, {n['upgrade_options']} upgrade options, "
        f"{n['conversion_entries']} conversions with {n['conversion_subtree_options']} sub-tree options "
        f"(import run #{out.run_id})"
    )
    return 0


def _raw_arg(args: argparse.Namespace) -> Path | None:
    from fh6.pipeline.sources.milleni import latest_raw_file

    raw = Path(args.file) if args.file else latest_raw_file(get_paths().raw)
    if raw is None or not raw.exists():
        print("No raw file found. Run `fh6 data fetch` first, or pass --file.", file=sys.stderr)
        return None
    return raw


def _cmd_validate(args: argparse.Namespace) -> int:
    raw = _raw_arg(args)
    return 2 if raw is None else _validate(raw)


def _cmd_import(args: argparse.Namespace) -> int:
    raw = _raw_arg(args)
    return 2 if raw is None else _import(raw)


def _cmd_status(_: argparse.Namespace) -> int:
    from fh6.db import connect

    paths = get_paths()
    print(f"Data directory: {paths.data}")
    if not paths.database.exists():
        print("No database yet.")
        return 0
    with connect(paths.database) as conn:
        rows = conn.execute(
            "SELECT r.id, s.key, r.kind, r.finished_at, r.status, r.raw_path, substr(r.file_sha256,1,12) AS sha "
            "FROM import_run r JOIN source s ON s.id=r.source_id ORDER BY r.id DESC LIMIT 20"
        ).fetchall()
    for r in rows:
        print(
            f"#{r['id']:<4} {r['key']:<14} {r['kind']:<9} {r['finished_at']}  {r['status']:<17} {r['sha']}  "
            f"{r['raw_path']}"
        )
    return 0


def _cmd_telemetry_record(args: argparse.Namespace) -> int:
    from datetime import UTC, datetime

    from fh6.telemetry.tools import record

    paths = get_paths()
    out = Path(args.out) if args.out else paths.telemetry / f"record_{datetime.now(UTC):%Y%m%d_%H%M%S}.bin"
    print(
        f"Listening on 127.0.0.1:{args.port} for {args.seconds:g} s. In FH6: Settings > HUD and Gameplay > Data Out on,"
    )
    print(f"IP 127.0.0.1, port {args.port}. Then drive (packets are sent only while driving).")
    n = record(args.port, args.seconds, out)
    print(f"Recorded {n} packets -> {out}")
    if n:
        return _print_inspect(out)
    print("No packets received. Check the Data Out settings and that you were driving.", file=sys.stderr)
    return 1


def _print_inspect(path: Path) -> int:
    from fh6.telemetry.tools import inspect

    r = inspect(path)
    print(
        f"Packets: {r['packets']}  sizes: {r['sizes']}  driving: {r['driving_packets']}  unparseable: {r['unparseable']}"
    )
    for c in r["layout_checks"]:
        print(f"  [{'ok' if c['ok'] else 'FAIL'}] {c['check']}: {c['detail']}")
    for i in r["identities"]:
        print(
            f"  CarOrdinal {i['car_ordinal']}  class {i['class_index']}  PI {i['pi']}  drivetrain {i['drivetrain_type']}  "
            f"cylinders {i['cylinders']}  ({i['packets']} packets)"
        )
    print(
        f"  Peak power {r['peak_power_kw']:.1f} kW, peak torque {r['peak_torque_nm']:.1f} N·m (over this recording)"
    )
    return 0


def _cmd_telemetry_inspect(args: argparse.Namespace) -> int:
    return _print_inspect(Path(args.file))


def _cmd_optimize_bench(args: argparse.Namespace) -> int:
    from fh6.db import connect
    from fh6.optimize.bench import bench, summary, write_report

    paths = get_paths()
    if not paths.database.exists():
        print("No database yet. Run `fh6 data import` first.", file=sys.stderr)
        return 1
    vary = [k for k in args.vary.split(",") if k]
    params = {
        "objective": args.objective,
        "budget_cr": args.budget,
        "vary": vary,
        "node_limit": args.node_limit,
    }
    with connect(paths.database) as conn:
        rows = bench(conn, args.objective, args.budget, vary, args.node_limit, args.cars)
    for s in summary(rows):
        print(
            f"{s['class']:<3} cars {s['cars']:>4}  exhaustive {s['exhaustive']:>4}  incomplete {s['incomplete']:>3}  "
            f"not run {s['not_run']:>3}  median {s['median_s']} s  max {s['max_s']} s"
        )
    print(f"Report: {write_report(paths.reports, params, rows)}")
    return 0


def _cmd_builds_generate(args: argparse.Namespace) -> int:
    from fh6.builddb.generate import Params, default_jobs, generate
    from fh6.db import connect

    paths = get_paths()
    if not paths.database.exists():
        print("No database yet. Run `fh6 data import` first.", file=sys.stderr)
        return 1
    p = Params(
        objective=args.objective,
        top_k=args.top,
        vary=[k for k in args.vary.split(",") if k],
        node_limit=args.node_limit,
        classes=[c for c in args.classes.split(",") if c] or None,
        car_ids=[int(c) for c in args.cars.split(",") if c] or None,
        jobs=args.jobs or default_jobs(),
    )

    def progress(done: int, total: int, secs: float) -> None:
        eta = secs / done * (total - done) if done else 0
        print(f"\r{done}/{total} cars  {secs:,.0f} s elapsed  ~{eta:,.0f} s left   ", end="", flush=True)

    with connect(paths.database) as conn:
        s = generate(conn, paths.database, p, progress)
    print(
        f"\nBuild database run #{s['run_id']}: {s['rows']} builds for {s['cars']} cars in {s['seconds']} s "
        f"({s['incomplete']} cars hit the node limit, {s['not_run']} not run)."
    )
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    # Bound to loopback only: this is a local, single-user application.
    uvicorn.run("fh6.api.app:app", host="127.0.0.1", port=args.port, reload=args.reload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fh6", description="FH6 Ultimate")
    p.add_argument("--version", action="version", version=f"fh6 {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    data = sub.add_parser("data", help="source data: fetch, validate, import, status")
    dsub = data.add_subparsers(dest="data_cmd", required=True)
    f = dsub.add_parser("fetch", help="download the milleni raw JSON into the local data directory")
    f.add_argument(
        "--no-validate",
        dest="validate",
        action="store_false",
        help="only download: skip validation and import",
    )
    f.add_argument(
        "--no-import", dest="import_", action="store_false", help="validate but do not import the cars"
    )
    f.set_defaults(func=_cmd_fetch)
    v = dsub.add_parser("validate", help="validate a raw file (default: the latest download)")
    v.add_argument("--file", help="path of a raw JSON file")
    v.set_defaults(func=_cmd_validate)
    im = dsub.add_parser(
        "import",
        help="validate a raw file and load its cars into the database (default: the latest download)",
    )
    im.add_argument("--file", help="path of a raw JSON file")
    im.set_defaults(func=_cmd_import)
    s = dsub.add_parser("status", help="list fetch and validation runs")
    s.set_defaults(func=_cmd_status)

    from fh6.telemetry.listener import DEFAULT_PORT

    tel = sub.add_parser("telemetry", help="FH6 Data Out: record and inspect real packets")
    tsub = tel.add_subparsers(dest="tel_cmd", required=True)
    tr = tsub.add_parser("record", help="record packets from the game into a file and check them")
    tr.add_argument("--port", type=int, default=DEFAULT_PORT)
    tr.add_argument("--seconds", type=float, default=15)
    tr.add_argument("--out", help="output file (default: data/telemetry/record_<time>.bin)")
    tr.set_defaults(func=_cmd_telemetry_record)
    ti = tsub.add_parser("inspect", help="check a recorded file against the documented packet layout")
    ti.add_argument("file")
    ti.set_defaults(func=_cmd_telemetry_inspect)

    op = sub.add_parser("optimize", help="build optimizer tools")
    osub = op.add_subparsers(dest="optimize_cmd", required=True)
    ob = osub.add_parser("bench", help="run the optimizer on every car and report timings per class")
    ob.add_argument(
        "--objective",
        default="max_power_to_weight",
        choices=["max_power", "max_power_to_weight", "min_weight"],
    )
    ob.add_argument("--budget", type=float, default=None, help="budget in CR (default: none)")
    ob.add_argument(
        "--vary", default="aspiration,drivetrain,body", help="conversion kinds the optimizer may change"
    )
    ob.add_argument("--node-limit", type=int, default=2_000_000)
    ob.add_argument("--cars", type=int, default=None, help="only the first N cars (for a quick check)")
    ob.set_defaults(func=_cmd_optimize_bench)

    builds = sub.add_parser("builds", help="build database for the All builds page")
    bsub = builds.add_subparsers(dest="builds_cmd", required=True)
    bg = bsub.add_parser(
        "generate", help="run the build recommender for every car and class cap and store the builds"
    )
    bg.add_argument(
        "--objective",
        default="max_power_to_weight",
        choices=["max_power", "max_power_to_weight", "min_weight"],
    )
    bg.add_argument("--top", type=int, default=3, help="builds kept per car, class cap and torque-gain rule")
    bg.add_argument(
        "--vary", default="aspiration,drivetrain", help="conversion kinds the recommender may change"
    )
    bg.add_argument(
        "--node-limit", type=int, default=300_000, help="per search; a car that hits it is marked incomplete"
    )
    bg.add_argument("--classes", default="", help="only these class caps, e.g. B,A,S1 (default: every class)")
    bg.add_argument("--cars", default="", help="only these car ids, comma separated")
    bg.add_argument("--jobs", type=int, default=0, help="worker processes (default: CPU count - 1)")
    bg.set_defaults(func=_cmd_builds_generate)

    sv = sub.add_parser("serve", help="run the local API on 127.0.0.1")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--reload", action="store_true")
    sv.set_defaults(func=_cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
