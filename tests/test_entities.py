"""Tests for the Milestone 2 core entities.

Values come from the made-up example rows in the sprint plan. They are not
patient data.
"""

import dataclasses
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from foundation_sprint.entities import (
    ParseStatus,
    SourceCoordinates,
    SourceRecord,
    SourceSchema,
    SourceSystem,
    SourceValue,
    TransformationRun,
)

FILE = "fixtures/lab_001.csv"
COLUMNS = (
    "PATIENT_ID",
    "ACC_NO",
    "TEST_CODE",
    "TEST_NAME",
    "RESULT_VAL",
    "RESULT_UNIT",
    "REF_RANGE",
    "COLL_DATE",
)
SHA = "a" * 64


def blank(field: str, value: str) -> dict[str, Any]:
    """Keyword arguments that set one text field, for dataclasses.replace."""
    return {field: value}


def at(column: str, row: int = 1) -> SourceCoordinates:
    return SourceCoordinates(file=FILE, row=row, column=column)


def text_value(column: str, raw: str, row: int = 1) -> SourceValue:
    return SourceValue(
        raw=raw,
        normalized=raw.strip(),
        normalization_rule="trim@v1",
        parse_status=ParseStatus.PARSED,
        coordinates=at(column, row),
    )


def make_system() -> SourceSystem:
    return SourceSystem(source_system_id="hospital_a_lab", name="Hospital A lab")


def make_schema() -> SourceSchema:
    return SourceSchema(
        schema_id="hospital_a_lab_csv",
        source_system_id="hospital_a_lab",
        version="1",
        columns=COLUMNS,
    )


def make_value() -> SourceValue:
    return SourceValue(
        raw=" 5.2 mg/dL ",
        normalized=Decimal("5.2"),
        normalization_rule="trim+parse_decimal@v3",
        parse_status=ParseStatus.PARSED,
        coordinates=at("RESULT_VAL"),
    )


def make_record(row: int = 1) -> SourceRecord:
    return SourceRecord(
        source_system_id="hospital_a_lab",
        schema_id="hospital_a_lab_csv",
        file=FILE,
        row=row,
        values=(
            text_value("ACC_NO", "ACC-2026-114872", row),
            text_value("TEST_CODE", "LAB0231", row),
        ),
    )


def make_run() -> TransformationRun:
    return TransformationRun(
        run_id="run-0001",
        source_system_id="hospital_a_lab",
        input_file=FILE,
        input_sha256=SHA,
        software_version="0.1.0",
        started_at=datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc),
    )


# --- Every entity is frozen ---------------------------------------------------

FROZEN_CASES = [
    pytest.param(make_system, "name", id="SourceSystem"),
    pytest.param(make_schema, "version", id="SourceSchema"),
    pytest.param(make_record, "row", id="SourceRecord"),
    pytest.param(make_value, "raw", id="SourceValue"),
    pytest.param(lambda: at("RESULT_VAL"), "row", id="SourceCoordinates"),
    pytest.param(make_run, "run_id", id="TransformationRun"),
]


@pytest.mark.parametrize(("factory", "field"), FROZEN_CASES)
def test_entity_is_immutable(factory: object, field: str) -> None:
    assert callable(factory)
    entity = factory()
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(entity, field, "changed")


@pytest.mark.parametrize(("factory", "field"), FROZEN_CASES)
def test_entity_cannot_gain_new_attributes(factory: object, field: str) -> None:
    assert callable(factory)
    entity = factory()
    with pytest.raises((dataclasses.FrozenInstanceError, AttributeError, TypeError)):
        setattr(entity, "extra", 1)


def test_entities_are_equal_and_hashable_by_value() -> None:
    assert make_value() == make_value()
    assert hash(make_record()) == hash(make_record())


# --- SourceValue: raw and normalised are kept together ------------------------


def test_source_value_keeps_raw_and_normalized_at_the_same_time() -> None:
    value = make_value()
    assert value.raw == " 5.2 mg/dL "
    assert value.normalized == Decimal("5.2")
    assert value.normalization_rule == "trim+parse_decimal@v3"
    assert value.parse_status is ParseStatus.PARSED
    assert value.coordinates == SourceCoordinates(FILE, 1, "RESULT_VAL")


def test_raw_is_kept_exactly_including_whitespace() -> None:
    raw = "\t 5.2  mg/dL \r"
    value = dataclasses.replace(make_value(), raw=raw)
    assert value.raw == raw


def test_raw_is_kept_when_normalisation_fails() -> None:
    value = SourceValue(
        raw="No growth after 48h",
        normalized=None,
        normalization_rule="trim+parse_decimal@v3",
        parse_status=ParseStatus.FAILED,
        coordinates=at("RESULT_VAL", 3),
    )
    assert value.raw == "No growth after 48h"
    assert value.normalized is None


def test_less_than_value_keeps_its_raw_text() -> None:
    value = SourceValue(
        raw="<0.01",
        normalized=None,
        normalization_rule="trim+parse_decimal@v3",
        parse_status=ParseStatus.FAILED,
        coordinates=at("RESULT_VAL", 2),
    )
    assert value.raw == "<0.01"


def test_not_done_is_kept_as_written_and_never_zero() -> None:
    value = text_value("RESULT_VAL", "Not done", row=4)
    assert value.raw == "Not done"
    assert value.normalized == "Not done"
    assert value.parse_status is ParseStatus.PARSED


@pytest.mark.parametrize("raw", ["", "   ", "\t"])
def test_blank_cell_is_empty_not_failed(raw: str) -> None:
    value = SourceValue(
        raw=raw,
        normalized=None,
        normalization_rule="trim@v1",
        parse_status=ParseStatus.EMPTY,
        coordinates=at("RESULT_UNIT"),
    )
    assert value.raw == raw
    assert value.parse_status is ParseStatus.EMPTY


@pytest.mark.parametrize(
    "rule", ["trim@v1", "trim+parse_decimal@v3", "split_value_unit@v12"]
)
def test_rule_with_name_and_version_is_accepted(rule: str) -> None:
    assert dataclasses.replace(make_value(), normalization_rule=rule)


@pytest.mark.parametrize(
    "rule",
    [
        "parse_decimal",
        "parse_decimal@",
        "@v3",
        "parse_decimal@3",
        "parse decimal@v3",
        "",
        "trim@v1x",
        "trim@v1\n",
    ],
)
def test_rule_without_name_and_version_is_rejected(rule: str) -> None:
    with pytest.raises(ValueError, match="name@version"):
        dataclasses.replace(make_value(), normalization_rule=rule)


def test_parsed_value_must_have_a_normalized_value() -> None:
    with pytest.raises(ValueError, match="PARSED"):
        dataclasses.replace(make_value(), normalized=None)

@pytest.mark.parametrize("zero", [Decimal("0"), 0])
def test_parsed_zero_is_a_valid_value(zero: object) -> None:
    value = dataclasses.replace(make_value(), normalized=zero)
    assert value.normalized == zero
    assert value.parse_status is ParseStatus.PARSED

@pytest.mark.parametrize("status", [ParseStatus.FAILED, ParseStatus.EMPTY])
def test_unparsed_value_must_not_have_a_normalized_value(status: ParseStatus) -> None:
    with pytest.raises(ValueError, match=status.value):
        SourceValue(
            raw="",
            normalized=Decimal("0"),
            normalization_rule="trim+parse_decimal@v3",
            parse_status=status,
            coordinates=at("RESULT_VAL"),
        )


def test_empty_status_requires_a_blank_raw_value() -> None:
    with pytest.raises(ValueError, match="EMPTY"):
        SourceValue(
            raw="Not done",
            normalized=None,
            normalization_rule="trim@v1",
            parse_status=ParseStatus.EMPTY,
            coordinates=at("RESULT_VAL"),
        )


# --- SourceCoordinates ---------------------------------------------------------


@pytest.mark.parametrize("row", [0, -1])
def test_coordinates_row_starts_at_one(row: int) -> None:
    with pytest.raises(ValueError, match="row"):
        SourceCoordinates(file=FILE, row=row, column="RESULT_VAL")


@pytest.mark.parametrize("field", ["file", "column"])
def test_coordinates_need_file_and_column(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        dataclasses.replace(at("RESULT_VAL"), **blank(field, " "))


# --- SourceSystem --------------------------------------------------------------


@pytest.mark.parametrize("field", ["source_system_id", "name"])
def test_source_system_fields_are_required(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        dataclasses.replace(make_system(), **blank(field, ""))


def test_source_system_id_must_not_contain_the_identity_separator() -> None:
    with pytest.raises(ValueError, match="separates"):
        dataclasses.replace(make_system(), source_system_id="hospital|a")


# --- SourceSchema ---------------------------------------------------------------


def test_schema_keeps_columns_in_file_order() -> None:
    assert make_schema().columns == COLUMNS


@pytest.mark.parametrize("field", ["schema_id", "source_system_id", "version"])
def test_schema_fields_are_required(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        dataclasses.replace(make_schema(), **blank(field, "  "))


def test_schema_needs_at_least_one_column() -> None:
    with pytest.raises(ValueError, match="at least one"):
        dataclasses.replace(make_schema(), columns=())


def test_schema_rejects_a_blank_column_name() -> None:
    with pytest.raises(ValueError, match="columns"):
        dataclasses.replace(make_schema(), columns=("ACC_NO", ""))


def test_schema_rejects_a_repeated_column_name() -> None:
    with pytest.raises(ValueError, match="repeat"):
        dataclasses.replace(make_schema(), columns=("ACC_NO", "ACC_NO"))


# --- SourceRecord -----------------------------------------------------------------


def test_record_returns_a_value_by_column() -> None:
    assert make_record().value("TEST_CODE").raw == "LAB0231"


def test_record_raises_for_a_column_it_does_not_hold() -> None:
    with pytest.raises(KeyError):
        make_record().value("SPECIMEN")


def test_record_rejects_a_value_from_another_row() -> None:
    with pytest.raises(ValueError, match="holds a value"):
        dataclasses.replace(
            make_record(), values=(text_value("ACC_NO", "ACC-2026-114873", row=2),)
        )


def test_record_rejects_a_value_from_another_file() -> None:
    other = SourceValue(
        raw="LAB0231",
        normalized="LAB0231",
        normalization_rule="trim@v1",
        parse_status=ParseStatus.PARSED,
        coordinates=SourceCoordinates(file="other.csv", row=1, column="TEST_CODE"),
    )
    with pytest.raises(ValueError, match="holds a value"):
        dataclasses.replace(make_record(), values=(other,))


def test_record_rejects_the_same_column_twice() -> None:
    with pytest.raises(ValueError, match="twice"):
        dataclasses.replace(
            make_record(),
            values=(text_value("ACC_NO", "A"), text_value("ACC_NO", "B")),
        )


def test_record_needs_at_least_one_value() -> None:
    with pytest.raises(ValueError, match="at least one"):
        dataclasses.replace(make_record(), values=())

@pytest.mark.parametrize("field", ["source_system_id", "schema_id"])
def test_record_fields_are_required(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        dataclasses.replace(make_record(), **blank(field, ""))

@pytest.mark.parametrize("row", [0, -3])
def test_record_row_starts_at_one(row: int) -> None:
    with pytest.raises(ValueError, match="row"):
        SourceRecord("hospital_a_lab", "hospital_a_lab_csv", FILE, row, ())


# --- TransformationRun ------------------------------------------------------------


@pytest.mark.parametrize(
    "field", ["run_id", "source_system_id", "input_file", "software_version"]
)
def test_run_fields_are_required(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        dataclasses.replace(make_run(), **blank(field, ""))


@pytest.mark.parametrize("sha", ["", "a" * 63, "a" * 65, "A" * 64, "g" * 64])
def test_run_input_hash_must_be_sha256_hex(sha: str) -> None:
    with pytest.raises(ValueError, match="sha256"):
        dataclasses.replace(make_run(), input_sha256=sha)


def test_run_start_time_must_include_a_time_zone() -> None:
    with pytest.raises(ValueError, match="time zone"):
        dataclasses.replace(make_run(), started_at=datetime(2026, 12, 12, 9, 0))


def test_run_accepts_any_time_zone() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    run = dataclasses.replace(make_run(), started_at=datetime(2026, 12, 12, 14, 30, tzinfo=ist))
    assert run.started_at == make_run().started_at
