"""Core entities: the source side of the pipeline (Milestone 2).

These are the records the parser produces and every later stage reads:

* ``SourceSystem``: the hospital or lab system a file came from.
* ``SourceSchema``: the column layout of one version of that system's files.
* ``SourceRecord``: one row of a source file, as a tuple of ``SourceValue``.
* ``SourceValue``: one cell, holding the raw text *and* the normalised value.
* ``TransformationRun``: one run of the pipeline over one input file.

Every entity is a frozen dataclass. A source fact must not change after it
has been read, so assigning to any field raises ``FrozenInstanceError``.

The constructors check their own invariants and raise ``ValueError`` when
one is broken. A broken invariant here is a programming error, not bad
data: a malformed source cell is still a valid ``SourceValue`` whose
``parse_status`` says what went wrong.

Rules from ``CLAUDE.md`` that these entities carry:

* Raw and normalised values are both retained, always, in the same record.
  ``SourceValue.raw`` is never trimmed or otherwise changed.
* Every normalisation names its rule and version: ``name@version``.
* These entities hold no FHIR logic and no knowledge of any target.
"""

import enum
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Final

# "name@version", for example "trim+parse_decimal@v3". The name may contain
# "+" to show composed steps. The version is "v" followed by a number.
_RULE_PATTERN: Final = re.compile(r"[A-Za-z0-9_+.\-]+@v[0-9]+")
_SHA256_PATTERN: Final = re.compile(r"[0-9a-f]{64}")

# Identity names are built as "resource_type|source_system_id|natural_key"
# (Milestone 4), so a source system id must not contain the separator.
_IDENTITY_SEPARATOR: Final = "|"


def _require_text(owner: str, field: str, value: str) -> None:
    if value.strip() == "":
        raise ValueError(f"{owner}.{field} must not be empty or whitespace")


class ParseStatus(enum.Enum):
    """What happened when a raw source value was normalised."""

    PARSED = "PARSED"
    """The rule succeeded. ``normalized`` holds the result."""

    EMPTY = "EMPTY"
    """The cell was empty or whitespace only. ``normalized`` is ``None``.

    Kept apart from ``FAILED``: a blank cell is a fact about the source,
    not a fault in the rule.
    """

    FAILED = "FAILED"
    """The rule did not recognise the value. ``normalized`` is ``None``.

    The rule stopped rather than guessed. ``raw`` is still kept, and what
    happens next is decided by the mapping rules, not here.
    """


@dataclass(frozen=True, slots=True)
class SourceCoordinates:
    """The exact location of one cell in a source file.

    ``row`` counts data rows from 1, not counting the header row.
    ``column`` is the column name exactly as it appears in the header.
    """

    file: str
    row: int
    column: str

    def __post_init__(self) -> None:
        _require_text("SourceCoordinates", "file", self.file)
        _require_text("SourceCoordinates", "column", self.column)
        if self.row < 1:
            raise ValueError(f"SourceCoordinates.row must be 1 or more, got {self.row}")


@dataclass(frozen=True, slots=True)
class SourceValue:
    """One source cell: the raw text and its normalised value, together.

    ``raw`` is kept exactly as it appeared, whitespace included, whether or
    not normalisation succeeded. It is never replaced by ``normalized``.
    """

    raw: str
    normalized: object | None
    normalization_rule: str
    parse_status: ParseStatus
    coordinates: SourceCoordinates

    def __post_init__(self) -> None:
        if _RULE_PATTERN.fullmatch(self.normalization_rule) is None:
            raise ValueError(
                "SourceValue.normalization_rule must be 'name@version', such as "
                f"'trim+parse_decimal@v3'. Got {self.normalization_rule!r}"
            )
        if self.parse_status is ParseStatus.PARSED:
            if self.normalized is None:
                raise ValueError("SourceValue: PARSED requires a normalized value")
        elif self.normalized is not None:
            raise ValueError(
                f"SourceValue: {self.parse_status.value} requires normalized to be None"
            )
        if self.parse_status is ParseStatus.EMPTY and self.raw.strip() != "":
            raise ValueError("SourceValue: EMPTY requires a blank raw value")
        if self.raw.strip() == "" and self.parse_status is not ParseStatus.EMPTY:
            raise ValueError("SourceValue: a blank raw value must be EMPTY")


@dataclass(frozen=True, slots=True)
class SourceSystem:
    """A system that sends us data, such as one hospital's lab system."""

    source_system_id: str
    name: str

    def __post_init__(self) -> None:
        _require_text("SourceSystem", "source_system_id", self.source_system_id)
        _require_text("SourceSystem", "name", self.name)
        if _IDENTITY_SEPARATOR in self.source_system_id:
            raise ValueError(
                f"SourceSystem.source_system_id must not contain "
                f"{_IDENTITY_SEPARATOR!r}: it separates the parts of identity names"
            )


@dataclass(frozen=True, slots=True)
class SourceSchema:
    """The column layout of one version of a source system's files.

    ``columns`` lists the header names in file order, exactly as authored.
    """

    schema_id: str
    source_system_id: str
    version: str
    columns: tuple[str, ...]

    def __post_init__(self) -> None:
        _require_text("SourceSchema", "schema_id", self.schema_id)
        _require_text("SourceSchema", "source_system_id", self.source_system_id)
        _require_text("SourceSchema", "version", self.version)
        if not self.columns:
            raise ValueError("SourceSchema.columns must name at least one column")
        for column in self.columns:
            _require_text("SourceSchema", "columns", column)
        if len(set(self.columns)) != len(self.columns):
            raise ValueError("SourceSchema.columns must not repeat a column name")


@dataclass(frozen=True, slots=True)
class SourceRecord:
    """One row of a source file, with one ``SourceValue`` per column.

    Every value must sit in this record's file and row. ``values`` is in
    file order, and no column appears twice.
    """

    source_system_id: str
    schema_id: str
    file: str
    row: int
    values: tuple[SourceValue, ...]

    def __post_init__(self) -> None:
        _require_text("SourceRecord", "source_system_id", self.source_system_id)
        _require_text("SourceRecord", "schema_id", self.schema_id)
        _require_text("SourceRecord", "file", self.file)
        if self.row < 1:
            raise ValueError(f"SourceRecord.row must be 1 or more, got {self.row}")
        if not self.values:
            raise ValueError("SourceRecord.values must hold at least one value")
        columns: set[str] = set()
        for value in self.values:
            where = value.coordinates
            if where.file != self.file or where.row != self.row:
                raise ValueError(
                    f"SourceRecord ({self.file!r}, row {self.row}) holds a value "
                    f"from ({where.file!r}, row {where.row})"
                )
            if where.column in columns:
                raise ValueError(f"SourceRecord has column {where.column!r} twice")
            columns.add(where.column)

    def value(self, column: str) -> SourceValue:
        """Return the value in ``column``. Raise ``KeyError`` if there is none."""
        for value in self.values:
            if value.coordinates.column == column:
                return value
        raise KeyError(column)


@dataclass(frozen=True, slots=True)
class TransformationRun:
    """One run of the pipeline over one input file.

    ``input_sha256`` fixes exactly which bytes were read, so a run can be
    traced back to its input and repeated.
    """

    run_id: str
    source_system_id: str
    input_file: str
    input_sha256: str
    software_version: str
    started_at: datetime

    def __post_init__(self) -> None:
        _require_text("TransformationRun", "run_id", self.run_id)
        _require_text("TransformationRun", "source_system_id", self.source_system_id)
        _require_text("TransformationRun", "input_file", self.input_file)
        _require_text("TransformationRun", "software_version", self.software_version)
        if _SHA256_PATTERN.fullmatch(self.input_sha256) is None:
            raise ValueError(
                "TransformationRun.input_sha256 must be 64 lower-case hex characters"
            )
        if self.started_at.tzinfo is None or self.started_at.utcoffset() is None:
            raise ValueError("TransformationRun.started_at must include a time zone")
