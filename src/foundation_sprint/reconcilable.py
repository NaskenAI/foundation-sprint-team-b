"""The reconcilable unit: what one countable source fact is (Milestone 3).

For lab data a result fact is the tuple::

    (source_system_id, accession, local_test_code, repetition)

The decisions behind every rule here are in ``docs/reconcilable-unit.md``.
The decisions are agreed: change this module only together with that
document, and only with all four engineers agreeing.

Summary of the rules:

* Every record is one fact. Nothing disappears between reading and counting.
* Key parts are compared after ``trim@v1``. Case is not changed.
* A record with a missing accession or test code is still one fact. It gets
  no identity: it is returned as a ``KeyQuarantine`` with the exact cell. No
  row number, row hash or generated sequence stands in for the key.
* A record with a blank patient is quarantined as ``MISSING_PATIENT_ID``:
  the Patient natural key is absent. A blank patient names nobody, so it
  never makes an accession conflict.
* Every row of an accession that names more than one patient is quarantined
  as ``ACCESSION_PATIENT_CONFLICT``.
* Every copy of an exact duplicate row is quarantined as ``DUPLICATE_ROW``.
  File order may number genuine repeats (rows that differ), never copies
  that cannot be told apart: that would be a generated sequence hiding a
  non-unique key (CLAUDE.md, identity boundary).
* Repetition is assigned in file order within each
  ``(source_system_id, accession, local_test_code)`` group, starting at 1,
  counting only the records that become facts.

Each record gets exactly one outcome. Precedence, first match wins: missing
accession, missing test code, missing patient, accession patient conflict,
duplicate row, fact.

A missing key part is bad data, so it is returned, not raised. Input in the
wrong order, or from more than one file, is a programming error and raises.
"""

import enum
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from foundation_sprint.entities import SourceCoordinates, SourceRecord
from foundation_sprint.ledger import ReconcilableUnit

KEY_RULE: Final = "trim@v1"

type FactKey = tuple[str, str, str, int]
"""``(source_system_id, accession, local_test_code, repetition)``."""


@dataclass(frozen=True, slots=True)
class KeyColumns:
    """Which source columns the reconcilable unit reads.

    These names belong to one source schema. Fixture 1 uses ``ACC_NO``,
    ``TEST_CODE`` and ``PATIENT_ID``. ``patient`` is not part of the key: it
    is read only to find an accession shared by more than one patient.
    """

    accession: str
    local_test_code: str
    patient: str


class KeyQuarantineReason(enum.Enum):
    """Why a record could not be given a fact identity."""

    MISSING_ACCESSION = "MISSING_ACCESSION"
    MISSING_TEST_CODE = "MISSING_TEST_CODE"
    MISSING_PATIENT_ID = "MISSING_PATIENT_ID"
    ACCESSION_PATIENT_CONFLICT = "ACCESSION_PATIENT_CONFLICT"
    DUPLICATE_ROW = "DUPLICATE_ROW"


@dataclass(frozen=True, slots=True)
class ResultFact:
    """One countable fact, with the source row it came from.

    ``record`` is evidence of where the fact came from. It is not part of
    the fact's identity: two runs over the same file give the same ``key``.
    """

    unit: ReconcilableUnit
    record: SourceCoordinates
    key_rule: str

    @property
    def source_system_id(self) -> str:
        """The system that produced the fact. Part of the unit (D5)."""
        return self.unit.source_system_id

    @property
    def key(self) -> FactKey:
        """The fact's identity: system, accession, local code, repetition."""
        return (
            self.unit.source_system_id,
            self.unit.accession,
            self.unit.local_code,
            self.unit.repetition,
        )


@dataclass(frozen=True, slots=True)
class KeyQuarantine:
    """A fact that gets no identity. It is counted, and it is QUARANTINED.

    ``coordinates`` is the cell that caused it: the missing key or patient
    cell, the patient cell for ``ACCESSION_PATIENT_CONFLICT``, or the test code cell
    for ``DUPLICATE_ROW``. When both the accession and the test code are
    missing, the accession is reported: the row is still one fact, so it
    gives one quarantine.

    ``related_rows`` are the other rows in the same conflict or duplicate
    set, so a reviewer sees the whole finding. Empty for a missing key.
    """

    source_system_id: str
    reason: KeyQuarantineReason
    coordinates: SourceCoordinates
    related_rows: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class ReconcilableUnits:
    """Every fact in one file: those with an identity, and those without."""

    facts: tuple[ResultFact, ...]
    quarantined: tuple[KeyQuarantine, ...]

    @property
    def fact_count(self) -> int:
        """The number of facts that went in. The invariant's left-hand side."""
        return len(self.facts) + len(self.quarantined)


def _trimmed(record: SourceRecord, column: str) -> str | None:
    """Return the ``trim@v1`` value in ``column``, or ``None`` if missing."""
    try:
        raw = record.value(column).raw
    except KeyError:
        return None
    trimmed = raw.strip()
    return trimmed or None


def _check_one_file_in_order(records: Sequence[SourceRecord]) -> None:
    file: str | None = None
    last_row = 0
    for record in records:
        if file is None:
            file = record.file
        elif record.file != file:
            raise ValueError(
                f"reconcilable_units takes one file at a time, got {file!r} "
                f"and {record.file!r}"
            )
        if record.row <= last_row:
            raise ValueError(
                f"reconcilable_units needs records in file order: row {record.row} "
                f"came after row {last_row}"
            )
        last_row = record.row


type _RowContent = tuple[str, frozenset[tuple[str, str]]]


def _row_content(record: SourceRecord) -> _RowContent:
    """What makes two rows exact duplicates: the system and every cell.

    Cells are compared after ``trim@v1``, the same rule as the key, so two
    rows that differ only in surrounding whitespace are duplicates.
    """
    cells = frozenset((v.coordinates.column, v.raw.strip()) for v in record.values)
    return record.source_system_id, cells


def reconcilable_units(
    records: Sequence[SourceRecord], key_columns: KeyColumns
) -> ReconcilableUnits:
    """Return the facts in ``records``, one outcome per record, in file order.

    ``records`` must come from one file, in file order: each row number
    greater than the last. A reordered file is a different extraction and
    must be read again, not sorted here (decision D4).
    """
    _check_one_file_in_order(records)

    # Patients named per accession. Every row carrying the accession counts,
    # including rows whose test code is missing. A blank patient names nobody.
    patients: dict[tuple[str, str], set[str]] = {}
    accession_rows: dict[tuple[str, str], list[int]] = {}
    for r in records:
        accession = _trimmed(r, key_columns.accession)
        if accession is None:
            continue
        acc_group = (r.source_system_id, accession)
        accession_rows.setdefault(acc_group, []).append(r.row)
        patient = _trimmed(r, key_columns.patient)
        if patient is not None:
            patients.setdefault(acc_group, set()).add(patient)

    copies: dict[_RowContent, list[int]] = {}
    for r in records:
        copies.setdefault(_row_content(r), []).append(r.row)

    facts: list[ResultFact] = []
    quarantined: list[KeyQuarantine] = []
    seen: dict[tuple[str, str, str], int] = {}

    def quarantine(
        r: SourceRecord, reason: KeyQuarantineReason, column: str, related: list[int]
    ) -> None:
        quarantined.append(
            KeyQuarantine(
                source_system_id=r.source_system_id,
                reason=reason,
                coordinates=SourceCoordinates(r.file, r.row, column),
                related_rows=tuple(row for row in related if row != r.row),
            )
        )

    for r in records:
        accession = _trimmed(r, key_columns.accession)
        test_code = _trimmed(r, key_columns.local_test_code)
        if accession is None:
            quarantine(r, KeyQuarantineReason.MISSING_ACCESSION, key_columns.accession, [])
            continue
        if test_code is None:
            quarantine(
                r, KeyQuarantineReason.MISSING_TEST_CODE, key_columns.local_test_code, []
            )
            continue
        if _trimmed(r, key_columns.patient) is None:
            quarantine(r, KeyQuarantineReason.MISSING_PATIENT_ID, key_columns.patient, [])
            continue
        accession_group = (r.source_system_id, accession)
        if len(patients.get(accession_group, ())) > 1:
            quarantine(
                r,
                KeyQuarantineReason.ACCESSION_PATIENT_CONFLICT,
                key_columns.patient,
                accession_rows[accession_group],
            )
            continue
        same = copies[_row_content(r)]
        if len(same) > 1:
            quarantine(
                r, KeyQuarantineReason.DUPLICATE_ROW, key_columns.local_test_code, same
            )
            continue

        group = (r.source_system_id, accession, test_code)
        repetition = seen.get(group, 0) + 1
        seen[group] = repetition
        facts.append(
            ResultFact(
                unit=ReconcilableUnit(r.source_system_id, accession, test_code, repetition),
                record=SourceCoordinates(r.file, r.row, key_columns.local_test_code),
                key_rule=KEY_RULE,
            )
        )

    return ReconcilableUnits(tuple(facts), tuple(quarantined))
