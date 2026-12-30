"""Source Fact Ledger: what happened to every fact the source asserted.

CLAUDE.md: "Every source fact ends in exactly one of: EMITTED, QUARANTINED,
EXCLUDED, LEDGER_ONLY." A ``LedgerEntry`` records one source fact and which of
those four states it ended in.

``LEDGER_ONLY`` is the state that keeps reconciliation honest. The source said
something real, it is preserved here with its coordinates and raw value, and
no base R4 element was the right home for it. That is a knowledge gap to
review, not data loss.

The control this module carries: a placement without a reason code raises
``MissingReasonError``, unless its status is ``EMITTED``.

A broken rule here is a programming error, so the constructors raise. Bad
source data is not an error here: it is a valid entry whose status is
``QUARANTINED``.

This module holds no FHIR logic. ``resource_ref`` and ``fhir_path`` are text
supplied by projection. It never creates an id: ``fact_id`` is given for every
fact with a reconcilable unit, and is ``None`` for a fact with no valid key.
"""

import enum
import re
from dataclasses import dataclass
from typing import Final

from foundation_sprint.entities import SourceCoordinates, SourceValue

# A machine-readable reason code, for example "NO_BASE_R4_ELEMENT".
_REASON_CODE_PATTERN: Final = re.compile(r"[A-Z][A-Z0-9_]*")


def _is_blank(value: str | None) -> bool:
    return value is None or value.strip() == ""


class PlacementStatus(enum.Enum):
    """Where a source fact ended. Every fact ends in exactly one of these."""

    EMITTED = "EMITTED"
    """Written into the FHIR output, at a named resource and path."""

    LEDGER_ONLY = "LEDGER_ONLY"
    """Real and preserved here, but no base R4 element is its home."""

    QUARANTINED = "QUARANTINED"
    """Bad or ambiguous. Held for someone to resolve."""

    EXCLUDED = "EXCLUDED"
    """Left out on purpose, under a named rule."""


class MissingReasonError(ValueError):
    """A fact that was not emitted has no reason code."""

    def __init__(self, status: PlacementStatus) -> None:
        super().__init__(
            f"Placement: {status.value} requires a reason_code. "
            "Only EMITTED may have none"
        )
        self.status = status


@dataclass(frozen=True, slots=True)
class ReconcilableUnit:
    """What counts as one fact: system, accession, local code and repetition.

    Decisions D5 to D7 in ``docs/reconcilable-unit.md``:

    * ``source_system_id`` is part of the key, so two systems that reuse an
      accession never share a fact.
    * The text parts are the ``trim@v1`` values. The raw text stays in the
      ``SourceValue``.
    * A unit always has every part. A fact with no valid key (a missing key
      part, a missing patient, a patient conflict or a duplicate row) gets no
      unit at all: its ``LedgerEntry`` has ``reconcilable_unit=None`` and
      ``fact_id=None``, and is ``QUARANTINED``. Nothing stands in for the
      missing key.

    ``repetition`` counts from 1.
    """

    source_system_id: str
    accession: str
    local_code: str
    repetition: int

    def __post_init__(self) -> None:
        for name in ("source_system_id", "accession", "local_code"):
            part: object = getattr(self, name)
            if not isinstance(part, str) or part.strip() == "":
                raise ValueError(
                    f"ReconcilableUnit.{name} must not be blank: a fact with a "
                    "missing key part gets no unit (D7)"
                )
            if part != part.strip():
                raise ValueError(
                    f"ReconcilableUnit.{name} must be the trim@v1 value, got {part!r}"
                )
        # Checked at run time too: entries built from a file bypass mypy.
        # ``True`` is an int in Python, so compare the exact type.
        repetition: object = self.repetition
        if type(repetition) is not int:
            raise ValueError(
                "ReconcilableUnit.repetition must be a whole number, "
                f"got {repetition!r}"
            )
        if self.repetition < 1:
            raise ValueError(
                f"ReconcilableUnit.repetition must be 1 or more, got {self.repetition}"
            )


@dataclass(frozen=True, slots=True)
class Placement:
    """The state a fact ended in, and why.

    ``reason_code`` is the machine-readable reason. ``reason`` is optional
    text for a person to read and never replaces the code. ``reason_rule``
    names the rule that excluded the fact.
    """

    status: PlacementStatus
    resource_ref: str | None = None
    fhir_path: str | None = None
    reason_code: str | None = None
    reason: str | None = None
    reason_rule: str | None = None

    def __post_init__(self) -> None:
        # Checked at run time too: entries built from a file bypass mypy, and
        # the text "EXCLUDED" would otherwise skip every rule below.
        status: object = self.status
        if not isinstance(status, PlacementStatus):
            raise ValueError(
                f"Placement.status must be a PlacementStatus, got {status!r}"
            )
        if self.status is PlacementStatus.EMITTED:
            if _is_blank(self.resource_ref) or _is_blank(self.fhir_path):
                raise ValueError(
                    "Placement: EMITTED requires resource_ref and fhir_path"
                )
        else:
            if _is_blank(self.reason_code):
                raise MissingReasonError(self.status)
            if self.resource_ref is not None or self.fhir_path is not None:
                raise ValueError(
                    f"Placement: {self.status.value} must not have a "
                    "resource_ref or fhir_path, because the fact is not in the output"
                )
        if self.reason_code is not None and (
            _REASON_CODE_PATTERN.fullmatch(self.reason_code) is None
        ):
            raise ValueError(
                "Placement.reason_code must be a code such as "
                f"'NO_BASE_R4_ELEMENT', not free text. Got {self.reason_code!r}"
            )
        if self.status is PlacementStatus.EXCLUDED and _is_blank(self.reason_rule):
            raise ValueError("Placement: EXCLUDED requires a reason_rule")


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    """One source fact and where it ended.

    ``source_system_id`` and ``value.coordinates`` are kept for every fact,
    including one with no reconcilable unit, so a quarantined fact can always
    be traced back to its system, file, row and column.

    A fact has no unit when it has no valid key: a missing key part
    (``MISSING_ACCESSION``, ``MISSING_TEST_CODE``), a missing patient
    (``MISSING_PATIENT_ID``), a patient conflict
    (``ACCESSION_PATIENT_CONFLICT``) or a duplicate row (``DUPLICATE_ROW``).
    Such a fact is ``QUARANTINED`` and has no ``fact_id`` either: D7 creates no
    identity for it. It is identified by ``source_system_id`` and
    ``value.coordinates``, which say where it came from, not what it is.

    ``value`` is the source cell itself, so the raw text, the normalised
    value, the rule that produced it and the exact coordinates always travel
    together and cannot drift apart.
    """

    fact_id: str | None
    source_system_id: str
    value: SourceValue
    reconcilable_unit: ReconcilableUnit | None
    placement: Placement

    def __post_init__(self) -> None:
        if _is_blank(self.source_system_id):
            raise ValueError(
                "LedgerEntry.source_system_id must not be empty or whitespace"
            )
        unit = self.reconcilable_unit
        if unit is None:
            if self.fact_id is not None:
                raise ValueError(
                    "LedgerEntry: a fact with no valid key has no fact_id (D7). "
                    "It is identified by source_system_id and its coordinates"
                )
            if self.placement.status is not PlacementStatus.QUARANTINED:
                raise ValueError(
                    "LedgerEntry: a fact with no valid key (missing key part, "
                    "missing patient, patient conflict or duplicate row) must be "
                    f"QUARANTINED, not {self.placement.status.value}"
                )
            return
        if _is_blank(self.fact_id):
            raise ValueError(
                "LedgerEntry.fact_id must not be empty or whitespace when the "
                "fact has a reconcilable unit"
            )
        if unit.source_system_id != self.source_system_id:
            raise ValueError(
                f"LedgerEntry: source_system_id {self.source_system_id!r} does not "
                f"match the unit's {unit.source_system_id!r}"
            )

    @property
    def source_coordinates(self) -> SourceCoordinates:
        """The file, row and column the fact came from."""
        return self.value.coordinates

    @property
    def raw_value(self) -> str:
        """The value exactly as it appeared in the source."""
        return self.value.raw

    @property
    def normalized_value(self) -> object | None:
        """The normalised value, or ``None`` if there is none."""
        return self.value.normalized

    @property
    def normalization_rule(self) -> str:
        """The rule that normalised the value, as ``name@version``."""
        return self.value.normalization_rule
