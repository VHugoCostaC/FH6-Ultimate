"""Human-readable (Markdown) and machine-readable (JSON) validation reports."""

from __future__ import annotations

import json
from pathlib import Path

from fh6.pipeline.validate.milleni import PARSER_VERSION, ValidationResult

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
EXAMPLES_PER_CODE = 10


def write_reports(
    out_dir: Path,
    run_id: int,
    validation_no: int,
    raw_name: str,
    sha256: str,
    result: ValidationResult,
) -> tuple[Path, Path]:
    """Write the reports for one validation.

    `validation_no` counts validations only (1 for the first one on a machine); `run_id` is the
    import_run row, shared with fetch runs, so it is shown as a secondary reference.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"validation_{validation_no:04d}_run{run_id:04d}"
    js = out_dir / f"{stem}.json"
    md = out_dir / f"{stem}.md"

    js.write_text(
        json.dumps(
            {
                "validation_no": validation_no,
                "run_id": run_id,
                "raw_file": raw_name,
                "sha256": sha256,
                "parser_version": PARSER_VERSION,
                "status": result.issues.status,
                "counts": result.issues.counts(),
                "stats": result.stats,
                "issues": [
                    {
                        "severity": i.severity,
                        "code": i.code,
                        "record_id": i.record_id,
                        "path": i.path,
                        "message": i.message,
                        "value": i.value,
                    }
                    for i in result.issues.issues
                ],
            },
            indent=1,
            ensure_ascii=False,
            default=str,
        ),
        encoding="utf-8",
    )
    md.write_text(render_markdown(run_id, validation_no, raw_name, sha256, result), encoding="utf-8")
    return md, js


def render_markdown(
    run_id: int, validation_no: int, raw_name: str, sha256: str, result: ValidationResult
) -> str:
    c = result.issues.counts()
    s = result.stats
    lines = [
        f"# Validation report #{validation_no}",
        "",
        f"- Import run: #{run_id} (fetches and validations share this numbering)",
        f"- File: `{raw_name}`",
        f"- SHA-256: `{sha256}`",
        f"- Parser: `{PARSER_VERSION}`",
        f"- Source generated: {s.get('source_generated') or 'not stated'}",
        f"- **Status: {result.issues.status}** — {c['error']} errors, {c['warning']} warnings, {c['info']} info",
        "",
        "Nothing in the data was modified. Every issue reports the value as found.",
        "",
        "## Contents",
        "",
        f"- Car records: {s.get('car_records')} (parsed: {s.get('cars_parsed')})",
        f"- Upgrade part types: {s.get('upgrade_part_types')}, options: {s.get('upgrade_options')}",
        f"- Conversion entries: {s.get('conversion_entries')}, options inside conversion sub-trees: "
        f"{s.get('conversion_subtree_options')}",
        f"- Classes: {', '.join(f'{k["name"]} ≤{k["maxPi"]}' for k in s.get('classes', []))}",
        f"- Cars per class: {_fmt_counts(s.get('cars_per_class', {}))}",
        f"- Cars per drive: {_fmt_counts(s.get('cars_per_drive', {}))}",
        "",
        "## Issues by code",
        "",
    ]
    groups = sorted(
        result.issues.by_code().items(), key=lambda kv: (SEVERITY_ORDER[kv[1][0].severity], kv[0])
    )
    if not groups:
        lines.append("No issues.")
    for code, items in groups:
        lines += [f"### `{code}` — {items[0].severity}, {len(items)}", ""]
        for i in items[:EXAMPLES_PER_CODE]:
            rid = f"car {i.record_id}: " if i.record_id else ""
            val = f" — value `{i.value_json()}`" if i.value is not None else ""
            lines.append(f"- {rid}{i.message} (`{i.path}`){val}")
        if len(items) > EXAMPLES_PER_CODE:
            lines.append(f"- … {len(items) - EXAMPLES_PER_CODE} more in the JSON report")
        lines.append("")
    return "\n".join(lines) + "\n"


def _fmt_counts(d: dict[str, int]) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(d.items())) or "—"
