"""Command line: `fh6 data fetch|validate|import|status` and `fh6 serve`."""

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
