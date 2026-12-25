"""Read a delimited source file into ``SourceRecord`` objects.

This is the smallest reader Milestone 3 needs: enough to turn a fixture into
records so the reconcilable unit and the evaluation can run on it. It is not
the Milestone 6 parser. It does not interpret any value: every cell is only
trimmed, under the rule ``trim@v1``.

Rules this module carries (``CLAUDE.md``):

* Raw and normalised values are both kept. ``SourceValue.raw`` is the cell
  exactly as it appeared, whitespace included.
* The normalisation names its rule and version: ``trim@v1``.
* No FHIR logic and no knowledge of any target.
"""

import csv
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from foundation_sprint.entities import (
    ParseStatus,
    SourceCoordinates,
    SourceRecord,
    SourceValue,
)

TRIM_RULE: Final = "trim@v1"


def trimmed_value(raw: str, coordinates: SourceCoordinates) -> SourceValue:
    """Return ``raw`` as a ``SourceValue`` normalised by ``trim@v1``.

    A cell that is empty or whitespace only is ``EMPTY``. Every other cell is
    ``PARSED``, with the surrounding whitespace removed.
    """
    trimmed = raw.strip()
    if trimmed == "":
        return SourceValue(raw, None, TRIM_RULE, ParseStatus.EMPTY, coordinates)
    return SourceValue(raw, trimmed, TRIM_RULE, ParseStatus.PARSED, coordinates)


def read_records(
    path: Path,
    *,
    file: str,
    source_system_id: str,
    schema_id: str,
    expected_columns: Sequence[str],
) -> tuple[SourceRecord, ...]:
    """Read ``path`` and return one ``SourceRecord`` per data row, in file order.

    ``file`` is the name the project uses for the file in coordinates, such
    as ``fixtures/lab_001.csv``. Rows count from 1, not counting the header.

    Raises ``ValueError`` if the header is not exactly ``expected_columns`` or
    a row has the wrong number of cells. A file in the wrong shape is not
    something this reader can quarantine row by row.
    """
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None or header != list(expected_columns):
            raise ValueError(
                f"{file}: header is {header!r}, expected {list(expected_columns)!r}"
            )
        records: list[SourceRecord] = []
        for row_number, cells in enumerate(reader, start=1):
            if len(cells) != len(header):
                raise ValueError(
                    f"{file}: row {row_number} has {len(cells)} cells, "
                    f"expected {len(header)}"
                )
            values = tuple(
                trimmed_value(raw, SourceCoordinates(file, row_number, column))
                for column, raw in zip(header, cells, strict=True)
            )
            records.append(
                SourceRecord(
                    source_system_id=source_system_id,
                    schema_id=schema_id,
                    file=file,
                    row=row_number,
                    values=values,
                )
            )
    return tuple(records)
