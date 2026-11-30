"""Runs only on a machine where `fh6 data fetch` has downloaded the real file (never in CI)."""

from __future__ import annotations

import json

import pytest

from fh6.config import get_paths
from fh6.pipeline.sources.milleni import latest_raw_file
from fh6.pipeline.validate.milleni import validate_document

RAW = latest_raw_file(get_paths().raw)
pytestmark = [pytest.mark.realdata, pytest.mark.skipif(RAW is None, reason="no real milleni file downloaded")]


def test_real_file_parses_every_car() -> None:
    assert RAW is not None
    doc = json.loads(RAW.read_text(encoding="utf-8"))
    res = validate_document(doc)
    errors = [i for i in res.issues.issues if i.severity == "error"]
    assert errors == [], errors[:5]
    assert res.stats["cars_parsed"] == res.stats["car_records"]
