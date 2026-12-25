"""Tests for the reconcilable unit: what one countable fact is.

Expected behaviour comes from ``docs/reconcilable-unit.md`` (decisions D1 to
D8), not from the code. The fixture 1 facts below were written out from
``fixtures/lab_001.csv`` by reading it. While that document is a draft, the
session may change a decision: change the document, then this test, then
the code. Never the other way round.
"""

import dataclasses

import pytest

from foundation_sprint.entities import SourceCoordinates, SourceRecord
from foundation_sprint.evaluation import LAB_001, load_units
from foundation_sprint.reconcilable import (
    KEY_RULE,
    KeyColumns,
    KeyQuarantineReason,
    reconcilable_units,
)
from foundation_sprint.source_csv import trimmed_value

SYSTEM = "DEMO_LIS"
FILE = "fixtures/lab_001.csv"
KEYS = KeyColumns(accession="ACC_NO", local_test_code="TEST_CODE")

# (row, accession, local_test_code, repetition): decision document, fixture 1 table.
FIXTURE_1_FACTS = [
    (1, "ACC-2025-114872", "LAB0231", 1),
    (2, "ACC-2025-114872", "LAB0412", 1),
    (3, "ACC-2025-114872", "LAB0518", 1),
    (4, "ACC-2025-114872", "LAB0412", 2),
    (5, "ACC-2025-114873", "LAB0231", 1),
    (6, "ACC-2025-114873", "LAB0412", 1),
    (7, "ACC-2025-114873", "LAB0518", 1),
    (8, "ACC-2025-114873", "LAB0788", 1),
    (9, "ACC-2025-114874", "LAB0231", 1),
    (10, "ACC-2025-114874", "LAB0412", 1),
    (11, "ACC-2025-114874", "LAB0518", 1),
    (12, "ACC-2025-114874", "LAB0655", 1),
    (13, "ACC-2025-114875", "LAB0231", 1),
    (14, "ACC-2025-114875", "LAB0412", 1),
    (15, "ACC-2025-114875", "LAB0518", 1),
    (16, "ACC-2025-114875", "ZZ9907", 1),
    (17, "ACC-2024-114876", "LAB0231", 1),
    (18, "ACC-2024-114876", "LAB0412", 1),
    (19, "ACC-2024-114876", "LAB0518", 1),
    (20, "ACC-2025-114877", "LAB0231", 1),
]


def record(row: int, accession: str, code: str, *, file: str = FILE) -> SourceRecord:
    return SourceRecord(
        source_system_id=SYSTEM,
        schema_id="lab_001",
        file=file,
        row=row,
        values=(
            trimmed_value(accession, SourceCoordinates(file, row, "ACC_NO")),
            trimmed_value(code, SourceCoordinates(file, row, "TEST_CODE")),
            trimmed_value("1.0", SourceCoordinates(file, row, "RESULT_VAL")),
        ),
    )


# 1. Fixture 1 gives 20 facts and no key quarantines, matching the table.
def test_fixture_1_gives_the_twenty_agreed_facts() -> None:
    units = load_units(LAB_001)
    assert units.quarantined == ()
    assert units.fact_count == 20
    got = [
        (f.record.row, f.unit.accession, f.unit.local_code, f.unit.repetition)
        for f in units.facts
    ]
    assert got == FIXTURE_1_FACTS
    assert all(f.source_system_id == SYSTEM for f in units.facts)


# 2. Rows 2 and 4 get repetitions 1 and 2. Every other fact gets 1.
def test_only_the_repeat_has_repetition_two() -> None:
    units = load_units(LAB_001)
    repeats = {f.record.row: f.unit.repetition for f in units.facts if f.unit.repetition != 1}
    assert repeats == {4: 2}
    first = next(f for f in units.facts if f.record.row == 2)
    assert first.unit.repetition == 1
    assert first.key[:3] == units.facts[3].key[:3]


# 3. The same records give identical output every time.
def test_same_input_gives_same_facts() -> None:
    assert load_units(LAB_001) == load_units(LAB_001)


# 4. A blank accession gives one quarantine with the cell, and no fact.
@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_accession_is_counted_and_quarantined(blank: str) -> None:
    units = reconcilable_units([record(1, blank, "LAB0231")], KEYS)
    assert units.facts == ()
    assert units.fact_count == 1
    (quarantine,) = units.quarantined
    assert quarantine.reason is KeyQuarantineReason.MISSING_ACCESSION
    assert quarantine.coordinates == SourceCoordinates(FILE, 1, "ACC_NO")


def test_blank_test_code_is_counted_and_quarantined() -> None:
    units = reconcilable_units([record(1, "ACC-1", " ")], KEYS)
    (quarantine,) = units.quarantined
    assert quarantine.reason is KeyQuarantineReason.MISSING_TEST_CODE
    assert quarantine.coordinates == SourceCoordinates(FILE, 1, "TEST_CODE")


def test_both_parts_missing_is_still_one_fact() -> None:
    units = reconcilable_units([record(1, "", "")], KEYS)
    assert units.fact_count == 1
    assert units.quarantined[0].reason is KeyQuarantineReason.MISSING_ACCESSION


def test_missing_key_column_is_quarantined() -> None:
    row = SourceRecord(
        SYSTEM,
        "lab_001",
        FILE,
        1,
        (trimmed_value("LAB0231", SourceCoordinates(FILE, 1, "TEST_CODE")),),
    )
    units = reconcilable_units([row], KEYS)
    assert units.quarantined[0].reason is KeyQuarantineReason.MISSING_ACCESSION


# 5. Two blank-accession rows with the same code: two quarantines, no shared key.
def test_blank_accessions_never_share_a_key() -> None:
    units = reconcilable_units([record(1, "", "LAB0231"), record(2, "", "LAB0231")], KEYS)
    assert units.facts == ()
    assert [q.coordinates.row for q in units.quarantined] == [1, 2]


# 6. Whitespace around a key value does not change the key. Case does.
def test_key_is_trimmed_but_case_is_kept() -> None:
    units = reconcilable_units(
        [
            record(1, "ACC-1", "LAB0231"),
            record(2, " ACC-1 ", "LAB0231 "),
            record(3, "ACC-1", "lab0231"),
        ],
        KEYS,
    )
    assert [f.unit.repetition for f in units.facts] == [1, 2, 1]
    assert units.facts[2].unit.local_code == "lab0231"
    assert all(f.key_rule == KEY_RULE == "trim@v1" for f in units.facts)


def test_raw_value_is_not_changed_by_the_key() -> None:
    row = record(1, " ACC-1 ", "LAB0231")
    reconcilable_units([row], KEYS)
    assert row.value("ACC_NO").raw == " ACC-1 "


# 7. Two identical rows are two facts.
def test_identical_rows_are_two_facts() -> None:
    units = reconcilable_units([record(1, "ACC-1", "LAB0231"), record(2, "ACC-1", "LAB0231")], KEYS)
    assert [f.unit.repetition for f in units.facts] == [1, 2]
    assert len({f.key for f in units.facts}) == 2


# 8. Every fact points back to its source row.
def test_every_fact_points_to_its_row() -> None:
    units = load_units(LAB_001)
    for row, fact in enumerate(units.facts, start=1):
        assert fact.record == SourceCoordinates(FILE, row, "TEST_CODE")


def test_source_row_is_not_part_of_identity() -> None:
    a = reconcilable_units([record(1, "ACC-1", "LAB0231")], KEYS).facts[0]
    b = reconcilable_units([record(7, "ACC-1", "LAB0231")], KEYS).facts[0]
    assert a.key == b.key
    assert a.record != b.record


# 9. facts + quarantines = facts that went in.
def test_every_record_is_counted_once() -> None:
    rows = [record(1, "ACC-1", "A"), record(2, "", "A"), record(3, "ACC-1", "A")]
    units = reconcilable_units(rows, KEYS)
    assert units.fact_count == len(rows) == len(units.facts) + len(units.quarantined)


def test_repetition_is_per_source_system() -> None:
    a = record(1, "ACC-1", "LAB0231")
    b = dataclasses.replace(record(2, "ACC-1", "LAB0231"), source_system_id="OTHER")
    units = reconcilable_units([a, b], KEYS)
    assert [f.unit.repetition for f in units.facts] == [1, 1]


# Programming errors raise.
def test_records_out_of_order_raise() -> None:
    with pytest.raises(ValueError, match="file order"):
        reconcilable_units([record(2, "ACC-1", "A"), record(1, "ACC-1", "A")], KEYS)


def test_repeated_row_number_raises() -> None:
    with pytest.raises(ValueError, match="file order"):
        reconcilable_units([record(1, "ACC-1", "A"), record(1, "ACC-1", "A")], KEYS)


def test_records_from_two_files_raise() -> None:
    with pytest.raises(ValueError, match="one file"):
        reconcilable_units(
            [record(1, "ACC-1", "A"), record(2, "ACC-1", "A", file="other.csv")], KEYS
        )


def test_no_records_gives_no_facts() -> None:
    assert reconcilable_units([], KEYS).fact_count == 0
