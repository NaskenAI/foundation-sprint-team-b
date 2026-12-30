"""Tests for Fixture 1: ``fixtures/lab_001.csv`` and its registry entry.

Expected behaviour comes from the Milestone 2 sprint plan (the Fixture 1
composition table) and the column list agreed with the tech lead, not from
the file. Do not change an expected value here to make a test pass: change
the fixture, or raise the question with the team.

The fixture is synthetic. Its registry entry says which parts came from
Synthea and which were written by hand. It holds no patient data.
"""

import csv
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from foundation_sprint.entities import (
    ParseStatus,
    SourceCoordinates,
    SourceRecord,
    SourceValue,
)
from foundation_sprint.registry import (
    Classification,
    DatasetRegistry,
    validate_dataset,
)

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
CSV_PATH = FIXTURES / "lab_001.csv"
REGISTRY_PATH = FIXTURES / "lab_001.registry.json"
PROVENANCE_PATH = FIXTURES / "lab_001.provenance.csv"
IDMAP_PATH = FIXTURES / "lab_001.idmap.csv"

# The path the rest of the project uses for this file, as in the sprint plan.
FILE = "fixtures/lab_001.csv"

COLUMNS = [
    "PATIENT_ID",
    "ACC_NO",
    "TEST_CODE",
    "TEST_NAME",
    "RESULT_VAL",
    "RESULT_UNIT",
    "REF_RANGE",
    "COLL_DATE",
]

# The one local code that is meant to have no mapping. Two mappable codes
# (LAB0655, LAB0788) also appear only once, so "appears once" is not the rule.
UNMAPPABLE_CODE = "ZZ9907"

NUMBER = re.compile(r"[0-9]+(\.[0-9]+)?")
NUMBER_THEN_UNIT = re.compile(r"[0-9]+(\.[0-9]+)? \S+")
RANGE = re.compile(r"[0-9]+(\.[0-9]+)?-[0-9]+(\.[0-9]+)?")
ABSENT = {"Not done", "Sample rejected"}

# COLL_DATE is date-only, day first. The days are the ones the tech lead
# listed in review.
DAY_FIRST_DATE = re.compile(r"[0-9]{2}/[0-9]{2}/[0-9]{4}")
COLLECTION_DAYS = {
    "28/09/2025",
    "01/01/2025",
    "02/10/2025",
    "11/11/2025",
    "19/02/2024",
    "29/11/2025",
}


@pytest.fixture(scope="module")
def raw_bytes() -> bytes:
    return CSV_PATH.read_bytes()


@pytest.fixture(scope="module")
def header(raw_bytes: bytes) -> list[str]:
    return next(csv.reader(raw_bytes.decode("utf-8").splitlines()))


@pytest.fixture(scope="module")
def rows(raw_bytes: bytes) -> list[dict[str, str]]:
    """The data rows, each cell exactly as it is in the file."""
    lines = list(csv.reader(raw_bytes.decode("utf-8").splitlines()))
    return [dict(zip(lines[0], line, strict=True)) for line in lines[1:]]


def results(rows: list[dict[str, str]]) -> list[str]:
    return [row["RESULT_VAL"] for row in rows]


def repeated_pairs(rows: list[dict[str, str]]) -> dict[tuple[str, str], int]:
    """Each (accession, local code) that occurs more than once, with its count."""
    counts = Counter((row["ACC_NO"], row["TEST_CODE"]) for row in rows)
    return {pair: count for pair, count in counts.items() if count > 1}


# --- The file -----------------------------------------------------------------


def test_file_is_plain_utf8_with_unix_line_endings(raw_bytes: bytes) -> None:
    """So the file is byte-for-byte the same on every machine."""
    assert not raw_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw_bytes
    assert raw_bytes.endswith(b"\n")
    raw_bytes.decode("utf-8")


def test_columns_are_the_eight_agreed_columns_in_order(header: list[str]) -> None:
    assert header == COLUMNS


def test_fixture_has_twenty_data_rows(rows: list[dict[str, str]]) -> None:
    assert len(rows) == 20


# --- The six row categories from the sprint plan ------------------------------


def test_every_result_has_one_of_the_four_expected_shapes(
    rows: list[dict[str, str]],
) -> None:
    """A number, a comparator, a number with its unit, or an absent reason."""
    for value in results(rows):
        assert (
            NUMBER.fullmatch(value) is not None
            or value in {"<0.01", ">1000"}
            or NUMBER_THEN_UNIT.fullmatch(value) is not None
            or value in ABSENT
        ), value


def test_two_comparator_rows(rows: list[dict[str, str]]) -> None:
    comparators = [value for value in results(rows) if value[:1] in ("<", ">")]

    assert sorted(comparators) == ["<0.01", ">1000"]


def test_two_rows_with_value_and_unit_in_one_field(
    rows: list[dict[str, str]],
) -> None:
    """The unit is inside RESULT_VAL, so RESULT_UNIT is empty on these rows."""
    combined = [
        row for row in rows if NUMBER_THEN_UNIT.fullmatch(row["RESULT_VAL"]) is not None
    ]

    assert len(combined) == 2
    assert [row["RESULT_UNIT"] for row in combined] == ["", ""]


def test_two_absent_rows_with_their_reasons(rows: list[dict[str, str]]) -> None:
    absent = [value for value in results(rows) if value in ABSENT]

    assert sorted(absent) == ["Not done", "Sample rejected"]


def test_one_row_with_the_unmappable_local_code(
    rows: list[dict[str, str]],
) -> None:
    assert [row["TEST_CODE"] for row in rows].count(UNMAPPABLE_CODE) == 1


def test_one_repeat_measurement(rows: list[dict[str, str]]) -> None:
    """Same accession and same local code, twice: two results, not a duplicate."""
    repeats = repeated_pairs(rows)

    assert list(repeats.values()) == [2]
    (pair,) = repeats
    first, second = [row for row in rows if (row["ACC_NO"], row["TEST_CODE"]) == pair]
    assert first["PATIENT_ID"] == second["PATIENT_ID"]
    assert first["RESULT_VAL"] != second["RESULT_VAL"]


def test_twelve_plain_numeric_rows_across_three_local_codes(
    rows: list[dict[str, str]],
) -> None:
    """Numeric rows, leaving out the unmappable row and the repeat."""
    (pair,) = repeated_pairs(rows)
    numeric = [
        row
        for row in rows
        if NUMBER.fullmatch(row["RESULT_VAL"]) is not None
        and row["TEST_CODE"] != UNMAPPABLE_CODE
    ]
    repeat_rows = [row for row in numeric if (row["ACC_NO"], row["TEST_CODE"]) == pair]
    plain = [row for row in numeric if row is not repeat_rows[-1]]

    assert len(plain) == 12
    assert {row["TEST_CODE"] for row in plain} == {"LAB0231", "LAB0412", "LAB0518"}
    assert all(row["RESULT_UNIT"] != "" for row in plain)


# --- Reference ranges ---------------------------------------------------------


def test_reference_range_is_free_text_in_mixed_shapes(
    rows: list[dict[str, str]],
) -> None:
    """Like a real export: a range, a limit, a word, and some left blank.

    The values were written by hand as test strings. They are not from
    Synthea and are not clinical claims.
    """
    ranges = [row["REF_RANGE"] for row in rows]

    assert any(RANGE.fullmatch(text) is not None for text in ranges)
    assert any(text[:1] in ("<", ">") for text in ranges)
    assert any(text.isalpha() for text in ranges)
    assert 1 <= ranges.count("") < len(ranges)


# --- Collection dates ---------------------------------------------------------


def test_collection_dates_are_date_only_day_first(rows: list[dict[str, str]]) -> None:
    """DD/MM/YYYY with no time, as the sprint plan asks.

    The ambiguous day-first date is one of the defects this fixture tests,
    so the format must not be tidied into an unambiguous one.
    """
    for row in rows:
        assert DAY_FIRST_DATE.fullmatch(row["COLL_DATE"]) is not None, row["COLL_DATE"]

    assert {row["COLL_DATE"] for row in rows} == COLLECTION_DAYS


def test_some_collection_dates_can_be_read_two_ways(
    rows: list[dict[str, str]],
) -> None:
    """Day and month both 12 or less, and different: 02/10 or 10/02?"""
    ambiguous = [
        row["COLL_DATE"]
        for row in rows
        if int(row["COLL_DATE"][:2]) <= 12
        and int(row["COLL_DATE"][3:5]) <= 12
        and row["COLL_DATE"][:2] != row["COLL_DATE"][3:5]
    ]

    assert ambiguous != []


def test_collection_date_is_the_day_of_the_synthea_encounter(
    rows: list[dict[str, str]],
) -> None:
    """Only the time was dropped: the day still matches the id map."""
    stamps = {
        line["fixture_acc_no"]: line["synthea_encounter_date"]
        for line in read_sidecar(IDMAP_PATH)
    }

    for row in rows:
        day, month, year = row["COLL_DATE"].split("/")
        assert stamps[row["ACC_NO"]].startswith(f"{year}-{month}-{day}T")


# --- Consistency --------------------------------------------------------------


def test_each_accession_belongs_to_one_patient(rows: list[dict[str, str]]) -> None:
    patients: dict[str, set[str]] = {}
    for row in rows:
        patients.setdefault(row["ACC_NO"], set()).add(row["PATIENT_ID"])

    assert all(len(ids) == 1 for ids in patients.values())


@pytest.mark.parametrize("column", ["PATIENT_ID", "ACC_NO", "TEST_CODE", "COLL_DATE"])
def test_key_columns_are_never_blank(rows: list[dict[str, str]], column: str) -> None:
    assert all(row[column].strip() != "" for row in rows)


def test_every_row_loads_as_a_source_record_with_raw_text_unchanged(
    rows: list[dict[str, str]],
) -> None:
    """The fixture fits the core entities, and no cell is altered on the way.

    Nothing is parsed here. A SourceValue with no normalized value must be
    EMPTY or FAILED, so FAILED is used only to build the record. It does not
    mean the cell failed to parse.
    """
    for number, row in enumerate(rows, start=1):
        record = SourceRecord(
            source_system_id="DEMO_LIS",
            schema_id="lab_001",
            file=FILE,
            row=number,
            values=tuple(
                SourceValue(
                    raw=cell,
                    normalized=None,
                    normalization_rule="none@v1",
                    parse_status=(
                        ParseStatus.EMPTY if cell.strip() == "" else ParseStatus.FAILED
                    ),
                    coordinates=SourceCoordinates(file=FILE, row=number, column=column),
                )
                for column, cell in row.items()
            ),
        )

        assert [value.raw for value in record.values] == list(row.values())


# --- The sidecar files --------------------------------------------------------


def read_sidecar(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_provenance_sidecar_has_one_line_for_every_fixture_row(
    rows: list[dict[str, str]],
) -> None:
    provenance = read_sidecar(PROVENANCE_PATH)

    assert [line["row"] for line in provenance] == [
        str(number) for number in range(1, len(rows) + 1)
    ]
    assert all(line["manually_authored"].strip() != "" for line in provenance)


def test_id_map_covers_every_patient_and_accession(
    rows: list[dict[str, str]],
) -> None:
    id_map = read_sidecar(IDMAP_PATH)

    assert {line["fixture_patient_id"] for line in id_map} == {
        row["PATIENT_ID"] for row in rows
    }
    assert {line["fixture_acc_no"] for line in id_map} == {
        row["ACC_NO"] for row in rows
    }


def test_no_synthea_identifier_appears_in_the_fixture(raw_bytes: bytes) -> None:
    """Fixture ids are assigned by hand. The Synthea ids stay in the sidecar."""
    text = raw_bytes.decode("utf-8")

    for line in read_sidecar(IDMAP_PATH):
        assert line["synthea_patient_id"] not in text
        assert line["synthea_encounter_id"] not in text


def test_sidecars_are_not_named_like_a_fixture_input() -> None:
    """A fixture input is ``lab_NNN.csv``. A loader must not pick up sidecars."""
    inputs = sorted(
        path.name
        for path in FIXTURES.glob("*.csv")
        if re.fullmatch(r"lab_[0-9]{3}\.csv", path.name) is not None
    )

    assert inputs == ["lab_001.csv"]


# --- The registry entry -------------------------------------------------------


@pytest.fixture(scope="module")
def entry_fields() -> dict[str, object]:
    fields: dict[str, object] = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return fields


def test_registry_entry_passes_registration(entry_fields: dict[str, object]) -> None:
    entry = DatasetRegistry().register_dataset(entry_fields)

    assert entry == validate_dataset(entry_fields)
    assert entry.classification is Classification.SYNTHETIC
    assert entry.source == "Synthea"


def test_registry_entry_names_the_synthea_version(
    entry_fields: dict[str, object],
) -> None:
    """So the fixture can be regenerated.

    The release label and the version the program reports differ, so both
    are recorded, with the commit and the SHA-256 as the exact identifiers.
    """
    provenance = validate_dataset(entry_fields).provenance

    assert "Synthea" in provenance
    assert "v4.0.0" in provenance
    assert "v3.4.0-18-ga07a65555" in provenance
    assert "a07a65555693beb64350c2fed7a8ded8901399c0" in provenance
    assert "ed43c20ad40ba5c3bc724503a5af032715fe3c491620b766148e7c2361e6ecc1" in provenance
    assert "seed 1001" in provenance


def test_registry_entry_says_the_times_were_dropped(
    entry_fields: dict[str, object],
) -> None:
    provenance = validate_dataset(entry_fields).provenance

    assert "DD/MM/YYYY" in provenance
    assert "times were dropped" in provenance


def test_registry_permission_names_the_synthea_licence(
    entry_fields: dict[str, object],
) -> None:
    """The licence is what governs reuse, so the entry must name it."""
    permission = validate_dataset(entry_fields).permission

    assert "Synthea" in permission
    assert "Apache License 2.0" in permission


def test_registry_entry_points_at_this_fixture(entry_fields: dict[str, object]) -> None:
    assert FILE in validate_dataset(entry_fields).provenance
