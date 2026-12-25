"""The reconcilable unit: what one countable source fact is (Milestone 3).

For lab data a result fact is the tuple::

    (source_system_id, accession, local_test_code, repetition)

The decisions behind every rule here are in ``docs/reconcilable-unit.md``.
While that document is a draft, so is this module: change both together.

Summary of the rules:

* Every record is one fact. Nothing disappears between reading and counting.
* Repetition is assigned in file order within each
  ``(source_system_id, accession, local_test_code)`` group, starting at 1.
* Key parts are compared after ``trim@v1``. Case is not changed.
* A record with a missing accession or test code is still one fact. It gets
  no identity: it is returned as a ``KeyQuarantine`` with the exact cell. No
  row number, row hash or generated sequence stands in for the key.
* Two identical rows are two facts.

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
    """Which source columns hold the accession and the local test code.

    These names belong to one source schema. Fixture 1 uses ``ACC_NO`` and
    ``TEST_CODE``.
    """

    accession: str
    local_test_code: str


class KeyQuarantineReason(enum.Enum):
    """Why a record could not be given a fact identity."""

    MISSING_ACCESSION = "MISSING_ACCESSION"
    MISSING_TEST_CODE = "MISSING_TEST_CODE"


@dataclass(frozen=True, slots=True)
class ResultFact:
    """One countable fact, with the source row it came from.

    ``record`` is evidence of where the fact came from. It is not part of
    the fact's identity: two runs over the same file give the same ``key``.
    """

    source_system_id: str
    unit: ReconcilableUnit
    record: SourceCoordinates
    key_rule: str

    @property
    def key(self) -> FactKey:
        """The fact's identity: system, accession, local code, repetition."""
        return (
            self.source_system_id,
            self.unit.accession,
            self.unit.local_code,
            self.unit.repetition,
        )


@dataclass(frozen=True, slots=True)
class KeyQuarantine:
    """A fact whose key is incomplete. It is counted, and it is QUARANTINED.

    ``coordinates`` is the cell that made the key incomplete. When both the
    accession and the test code are missing, the accession is reported: the
    row is still one fact, so it gives one quarantine.
    """

    source_system_id: str
    reason: KeyQuarantineReason
    coordinates: SourceCoordinates


@dataclass(frozen=True, slots=True)
class ReconcilableUnits:
    """Every fact in one file: those with an identity, and those without."""

    facts: tuple[ResultFact, ...]
    quarantined: tuple[KeyQuarantine, ...]

    @property
    def fact_count(self) -> int:
        """The number of facts that went in. The invariant's left-hand side."""
        return len(self.facts) + len(self.quarantined)


def _key_part(record: SourceRecord, column: str) -> str | None:
    """Return the trimmed key value in ``column``, or ``None`` if missing."""
    try:
        raw = record.value(column).raw
    except KeyError:
        return None
    trimmed = raw.strip()
    return trimmed or None


def reconcilable_units(
    records: Sequence[SourceRecord], key_columns: KeyColumns
) -> ReconcilableUnits:
    """Return the facts in ``records``, one per record, in file order.

    ``records`` must come from one file, in file order: each row number
    greater than the last. A reordered file is a different extraction and
    must be read again, not sorted here (decision D4).
    """
    facts: list[ResultFact] = []
    quarantined: list[KeyQuarantine] = []
    seen: dict[tuple[str, str, str], int] = {}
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

        accession = _key_part(record, key_columns.accession)
        test_code = _key_part(record, key_columns.local_test_code)
        if accession is None or test_code is None:
            missing_column, reason = (
                (key_columns.accession, KeyQuarantineReason.MISSING_ACCESSION)
                if accession is None
                else (key_columns.local_test_code, KeyQuarantineReason.MISSING_TEST_CODE)
            )
            quarantined.append(
                KeyQuarantine(
                    source_system_id=record.source_system_id,
                    reason=reason,
                    coordinates=SourceCoordinates(record.file, record.row, missing_column),
                )
            )
            continue

        group = (record.source_system_id, accession, test_code)
        repetition = seen.get(group, 0) + 1
        seen[group] = repetition
        facts.append(
            ResultFact(
                source_system_id=record.source_system_id,
                unit=ReconcilableUnit(accession, test_code, repetition),
                record=SourceCoordinates(
                    record.file, record.row, key_columns.local_test_code
                ),
                key_rule=KEY_RULE,
            )
        )

    return ReconcilableUnits(tuple(facts), tuple(quarantined))
