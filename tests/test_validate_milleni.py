from __future__ import annotations

import copy
from typing import Any

import pytest
import synthetic

from fh6.pipeline.validate.milleni import class_for_pi, parse_percent, validate_document


def codes(doc: Any, severity: str | None = None) -> set[str]:
    res = validate_document(doc)
    return {i.code for i in res.issues.issues if severity is None or i.severity == severity}


def test_clean_synthetic_document_has_no_errors_or_warnings() -> None:
    res = validate_document(synthetic.document())
    bad = [i for i in res.issues.issues if i.severity != "info"]
    assert bad == []
    assert res.issues.status == "ok"
    assert len(res.cars) == 2
    assert res.stats["upgrade_options"] == 10  # 5 per synthetic car
    assert res.stats["conversion_subtree_options"] == 4


def test_nulls_are_reported_as_info_and_kept() -> None:
    res = validate_document(synthetic.document())
    nulls = {i.path for i in res.issues.issues if i.code == "car.null_value"}
    assert "$.cars[*].sourceDetail" in nulls
    assert all(c.sourceDetail is None for c in res.cars)


def test_validation_never_modifies_the_input() -> None:
    doc = synthetic.document()
    doc["cars"][0]["lb"] = 1  # inconsistent on purpose
    before = copy.deepcopy(doc)
    res = validate_document(doc)
    assert doc == before
    assert res.cars[0].lb == 1


@pytest.mark.parametrize(
    ("mutate", "code", "severity"),
    [
        (lambda d: d["meta"].update(carCount=3), "meta.car_count_mismatch", "error"),
        (lambda d: d.pop("classes"), "doc.missing_key", "error"),
        (lambda d: d.update(extra=1), "doc.unknown_key", "warning"),
        (lambda d: d["classes"][1].update(maxPi=300), "classes.order", "error"),
        (lambda d: d["cars"][1].update(id=9001), "car.duplicate_id", "error"),
        (lambda d: d["cars"][0].update(pi=1200), "car.pi_out_of_range", "error"),
        (lambda d: d["cars"][0].update(cls="B"), "car.class_mismatch", "warning"),
        (lambda d: d["cars"][0].update(lb=10), "car.unit_mismatch", "warning"),
        (lambda d: d["cars"][0].update(b60ft=None), "car.unit_pair_incomplete", "warning"),
        (lambda d: d["cars"][0].update(drive="4WD"), "car.unknown_drive", "warning"),
        (lambda d: d["cars"][0].update(driveSwaps=["RWD"]), "car.drive_swap_is_stock", "warning"),
        (lambda d: d["cars"][0]["ratings"].update(speed=11), "car.range", "warning"),
        (lambda d: d["cars"][0].pop("tires"), "car.missing_key", "warning"),
        (lambda d: d["cars"][0].update(newField=1), "car.unknown_key", "warning"),
        (lambda d: d["cars"][0].update(pi="abc"), "car.parse_error", "error"),
        (lambda d: d["cars"][0]["detail"]["curve"]["kw"].pop(), "curve.length_mismatch", "error"),
        (
            lambda d: d["cars"][0]["detail"]["curve"]["kw"].__setitem__(5, 999.0),
            "curve.power_torque_inconsistent",
            "warning",
        ),
        (
            lambda d: d["cars"][0]["detail"]["upgrades"][0]["types"][0]["options"][1].update(stock=True),
            "upgrade.stock_count",
            "warning",
        ),
        (
            lambda d: d["cars"][0]["detail"]["upgrades"][0]["types"][0]["options"][1]["attrs"].update(
                {"Torque gain": "lots"}
            ),
            "upgrade.bad_percent",
            "warning",
        ),
        (
            lambda d: d["cars"][0]["detail"]["upgrades"][1]["types"][0]["options"][0]["attrs"].update(
                {"Total mass (kg)": 5000}
            ),
            "car.mass_mismatch",
            "warning",
        ),
        (
            lambda d: d["cars"][0]["detail"]["aspirationOptions"][0]["parts"][0]["options"][1].update(
                price=-5
            ),
            "upgrade.negative_price",
            "warning",
        ),
    ],
)
def test_each_rule_fires(mutate: Any, code: str, severity: str) -> None:
    doc = synthetic.document()
    mutate(doc)
    assert code in codes(doc, severity)


def test_slot_added_by_a_conversion_may_have_no_stock_option() -> None:
    doc = synthetic.document()
    sub = doc["cars"][0]["detail"]["aspirationOptions"][0]["parts"][0]["options"]
    sub[0]["stock"] = False
    assert "upgrade.stock_count" not in codes(doc)
    sub[0]["stock"] = True
    sub[1]["stock"] = True
    assert "upgrade.stock_count" in codes(doc, "warning")


def test_parse_error_on_one_car_keeps_the_others() -> None:
    doc = synthetic.document()
    doc["cars"][0]["pi"] = "abc"
    res = validate_document(doc)
    assert [c.id for c in res.cars] == [9002]
    assert res.issues.status == "failed"


def test_non_object_document() -> None:
    assert codes([1, 2]) == {"doc.not_object"}


def test_class_for_pi_uses_source_table() -> None:
    from fh6.pipeline.schema.milleni import CarClass

    classes = [CarClass.model_validate(c) for c in synthetic.CLASSES]
    assert class_for_pi(100, classes) == "D"
    assert class_for_pi(400, classes) == "D"
    assert class_for_pi(401, classes) == "C"
    assert class_for_pi(901, classes) == "R"
    assert class_for_pi(999, classes) == "X"


@pytest.mark.parametrize(
    ("raw", "expected"), [("+3.9%", 3.9), ("-1.5 %", -1.5), ("2%", 2.0), ("x", None), (2.5, None)]
)
def test_parse_percent(raw: object, expected: float | None) -> None:
    assert parse_percent(raw) == expected
