"""forza6-db.milleni.me raw JSON: download with provenance.

The site offers this file through an explicit "Download the raw data (JSON)" link. It grants no licence, so the
file is stored only in the local, git-ignored data directory and is never redistributed (docs/02 §6).
"""

from __future__ import annotations

import re
import shutil
import tempfile
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from fh6.pipeline.sources.base import Manifest, SourceInfo, sha256_file

SOURCE = SourceInfo(
    key="milleni_json",
    name="Forza Horizon 6 Car Database (forza6-db.milleni.me) raw JSON",
    url="https://forza6-db.milleni.me/data/fh6_cars.json",
    terms_note=(
        "No licence or terms published. Offered as an explicit download link. Fan-made, data stated to be "
        "extracted from the game database. Local personal use only; never commit or redistribute."
    ),
)

USER_AGENT = "FH6-Ultimate-local-importer/0.1"
TIMEOUT_S = 120


def fetch(raw_dir: Path, url: str = SOURCE.url, now: datetime | None = None) -> tuple[Path, Manifest]:
    """Download the JSON into raw_dir/milleni/, write its manifest, and return both.

    The file name carries the fetch date and a hash prefix, so earlier snapshots are kept side by side.
    """
    now = now or datetime.now(UTC)
    target_dir = raw_dir / "milleni"
    target_dir.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with tempfile.NamedTemporaryFile(dir=target_dir, delete=False, suffix=".part") as tmp:
        tmp_path = Path(tmp.name)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:  # noqa: S310 (fixed https URL)
                last_modified = resp.headers.get("Last-Modified")
                etag = resp.headers.get("ETag")
                shutil.copyfileobj(resp, tmp)
        except BaseException:
            tmp.close()
            tmp_path.unlink(missing_ok=True)
            raise

    digest = sha256_file(tmp_path)
    final = target_dir / f"fh6_cars_{now:%Y%m%d}_{digest[:12]}.json"
    if final.exists():
        tmp_path.unlink()
    else:
        tmp_path.replace(final)

    manifest = Manifest(
        source_key=SOURCE.key,
        url=url,
        fetched_at=now.isoformat(timespec="seconds"),
        file_name=final.name,
        file_bytes=final.stat().st_size,
        sha256=digest,
        http_last_modified=last_modified,
        http_etag=etag,
    )
    manifest.write(final)
    return final, manifest


RAW_NAME_RE = re.compile(r"^fh6_cars_\d{8}_[0-9a-f]{12}\.json$")


def latest_raw_file(raw_dir: Path) -> Path | None:
    """The newest downloaded raw file. Only exact raw names match, never `<raw>.manifest.json` or other files."""
    files = sorted(
        (p for p in (raw_dir / "milleni").glob("fh6_cars_*.json") if RAW_NAME_RE.match(p.name)),
        key=lambda p: (p.stat().st_mtime, p.name),
    )
    return files[-1] if files else None
