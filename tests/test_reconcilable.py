"""Tests for the reconcilable unit: what one countable fact is.

Expected behaviour comes from ``docs/reconcilable-unit.md`` (decisions D1 to
D9), not from the code. The fixture 1 facts below were written out from
``fixtures/lab_001.csv`` by reading it. The decisions are agreed. To change
one, all four engineers agree, then change the document, then this test,
then the code. Never the other way round.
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
KEYS = KeyColumns(accession="ACC_NO", local_test_code="TEST_CODE", patient="PATIENT_ID")
DUPLICATE_ROW = KeyQuarantineReason.DUPLICATE_ROW
CONFLICT = KeyQuarantineReason.ACCESSION_PATIENT_CONFLICT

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


def record(
    row: int,
    accession: str,
    code: str,
    *,
    file: str = FILE,
    patient: str = "MRN1",
    value: str | None = None,
) -> SourceRecord:
    """A test row. By default each row has its own result value, so rows are
    genuine repeats, not exact duplicates, unless ``value`` is given.
    """
    return SourceRecord(
        source_system_id=SYSTEM,
        schema_id="lab_001",
        file=file,
        row=row,
        values=(
            trimmed_value(patient, SourceCoordinates(file, row, "PATIENT_ID")),
            trimmed_value(accession, SourceCoordinates(file, row, "ACC_NO")),
            trimmed_value(code, SourceCoordinates(file, row, "TEST_CODE")),
            trimmed_value(
                value if value is not None else f"{row}.0",
                SourceCoordinates(file, row, "RESULT_VAL"),
            ),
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


# 7. Exact duplicate rows: every copy is quarantined, none becomes a fact.
#    Numbering copies by file order would be a generated sequence hiding a
#    non-unique key (CLAUDE.md, identity boundary).
def test_identical_rows_are_all_quarantined_as_duplicates() -> None:
    rows = [
        record(1, "ACC-1", "LAB0231", value="5.0"),
        record(2, "ACC-1", "LAB0231", value="5.0"),
    ]
    units = reconcilable_units(rows, KEYS)
    assert units.facts == ()
    assert [(q.reason, q.coordinates.row, q.related_rows) for q in units.quarantined] == [
        (DUPLICATE_ROW, 1, (2,)),
        (DUPLICATE_ROW, 2, (1,)),
    ]
    assert units.quarantined[0].coordinates == SourceCoordinates(FILE, 1, "TEST_CODE")
    assert units.fact_count == 2


def test_three_copies_give_three_quarantines() -> None:
    rows = [record(n, "ACC-1", "LAB0231", value="5.0") for n in (1, 2, 3)]
    units = reconcilable_units(rows, KEYS)
    assert [q.reason for q in units.quarantined] == [DUPLICATE_ROW] * 3
    assert units.quarantined[2].related_rows == (1, 2)


def test_rows_differing_only_in_whitespace_are_duplicates() -> None:
    rows = [
        record(1, "ACC-1", "LAB0231", value="5.0"),
        record(2, " ACC-1", "LAB0231 ", value=" 5.0 "),
    ]
    units = reconcilable_units(rows, KEYS)
    assert [q.reason for q in units.quarantined] == [DUPLICATE_ROW, DUPLICATE_ROW]


def test_genuine_repeats_are_numbered_in_file_order() -> None:
    """Same accession and code, different values: repeats, not duplicates."""
    rows = [
        record(1, "ACC-1", "LAB0412", value="3.4"),
        record(2, "ACC-1", "LAB0412", value="1.6"),
    ]
    units = reconcilable_units(rows, KEYS)
    assert units.quarantined == ()
    assert [f.unit.repetition for f in units.facts] == [1, 2]


def test_duplicates_do_not_use_up_a_repetition_number() -> None:
    """Repetition counts only records that become facts, so it has no gaps."""
    rows = [
        record(1, "ACC-1", "LAB0412", value="3.4"),
        record(2, "ACC-1", "LAB0412", value="3.4"),
        record(3, "ACC-1", "LAB0412", value="1.6"),
    ]
    units = reconcilable_units(rows, KEYS)
    assert [q.coordinates.row for q in units.quarantined] == [1, 2]
    assert [(f.record.row, f.unit.repetition) for f in units.facts] == [(3, 1)]


def test_duplicates_are_per_source_system() -> None:
    a = record(1, "ACC-1", "LAB0231", value="5.0")
    b = dataclasses.replace(
        record(2, "ACC-1", "LAB0231", value="5.0"), source_system_id="OTHER"
    )
    units = reconcilable_units([a, b], KEYS)
    assert units.quarantined == ()
    assert len(units.facts) == 2


# 7b. An accession naming more than one patient: every row of it is quarantined.
def test_accession_with_two_patients_quarantines_every_row() -> None:
    rows = [
        record(1, "ACC-1", "LAB0231", patient="MRN1"),
        record(2, "ACC-1", "LAB0412", patient="MRN1"),
        record(3, "ACC-1", "LAB0518", patient="MRN2"),
        record(4, "ACC-2", "LAB0231", patient="MRN3"),
    ]
    units = reconcilable_units(rows, KEYS)
    assert [(q.reason, q.coordinates.row, q.related_rows) for q in units.quarantined] == [
        (CONFLICT, 1, (2, 3)),
        (CONFLICT, 2, (1, 3)),
        (CONFLICT, 3, (1, 2)),
    ]
    assert units.quarantined[0].coordinates == SourceCoordinates(FILE, 1, "PATIENT_ID")
    assert [f.record.row for f in units.facts] == [4]


def test_patient_conflict_takes_precedence_over_duplicate() -> None:
    rows = [
        record(1, "ACC-1", "LAB0231", patient="MRN1", value="5.0"),
        record(2, "ACC-1", "LAB0231", patient="MRN1", value="5.0"),
        record(3, "ACC-1", "LAB0412", patient="MRN2"),
    ]
    units = reconcilable_units(rows, KEYS)
    assert [q.reason for q in units.quarantined] == [CONFLICT] * 3


def test_row_missing_test_code_still_reveals_a_patient_conflict() -> None:
    """The check covers every row sharing the accession. That row keeps its
    own reason: one row, one outcome, missing key first."""
    rows = [
        record(1, "ACC-1", "LAB0231", patient="MRN1"),
        record(2, "ACC-1", "", patient="MRN2"),
    ]
    units = reconcilable_units(rows, KEYS)
    assert [q.reason for q in units.quarantined] == [
        CONFLICT,
        KeyQuarantineReason.MISSING_TEST_CODE,
    ]


def test_patient_ids_are_compared_after_trim() -> None:
    rows = [
        record(1, "ACC-1", "LAB0231", patient="MRN1"),
        record(2, "ACC-1", "LAB0412", patient=" MRN1 "),
    ]
    assert reconcilable_units(rows, KEYS).quarantined == ()


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_patient_is_a_missing_key_not_a_conflict(blank: str) -> None:
    """The Patient natural key is absent, so that row is quarantined. A blank
    patient names nobody, so the accession's other rows stay facts."""
    rows = [
        record(1, "ACC-1", "LAB0231", patient="MRN1"),
        record(2, "ACC-1", "LAB0412", patient=blank),
    ]
    units = reconcilable_units(rows, KEYS)
    (quarantine,) = units.quarantined
    assert quarantine.reason is KeyQuarantineReason.MISSING_PATIENT_ID
    assert quarantine.coordinates == SourceCoordinates(FILE, 2, "PATIENT_ID")
    assert quarantine.related_rows == ()
    assert [f.record.row for f in units.facts] == [1]


def test_missing_key_part_takes_precedence_over_missing_patient() -> None:
    units = reconcilable_units([record(1, "", "LAB0231", patient="")], KEYS)
    assert units.quarantined[0].reason is KeyQuarantineReason.MISSING_ACCESSION


def test_missing_patient_takes_precedence_over_duplicate() -> None:
    rows = [
        record(1, "ACC-1", "LAB0231", patient="", value="5.0"),
        record(2, "ACC-1", "LAB0231", patient="", value="5.0"),
    ]
    reasons = [q.reason for q in reconcilable_units(rows, KEYS).quarantined]
    assert reasons == [KeyQuarantineReason.MISSING_PATIENT_ID] * 2


def test_fixture_1_has_no_conflicts_and_no_duplicates() -> None:
    reasons = {q.reason for q in load_units(LAB_001).quarantined}
    assert reasons.isdisjoint({CONFLICT, DUPLICATE_ROW})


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
    rows = [
        record(1, "ACC-1", "A"),
        record(2, "", "A"),
        record(3, "ACC-1", "A"),
        record(4, "ACC-2", "B", value="9"),
        record(5, "ACC-2", "B", value="9"),
        record(6, "ACC-3", "C", patient="MRN1"),
        record(7, "ACC-3", "C", patient="MRN2"),
    ]
    units = reconcilable_units(rows, KEYS)
    assert units.fact_count == len(rows) == len(units.facts) + len(units.quarantined)
    every_row = sorted(
        [f.record.row for f in units.facts] + [q.coordinates.row for q in units.quarantined]
    )
    assert every_row == [r.row for r in rows]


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
