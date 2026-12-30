"""Evaluation: compare a run's outcomes with the hand-written golden set.

Run it with ``make eval``, or ``python -m foundation_sprint.evaluation``.

It prints one line per fact and a summary in which every number states its
denominator ("19 of 20 facts"). Until the Milestone 6 pipeline exists there
are no actual outcomes, so the report says so rather than showing a score.

The golden set is a CSV with one row per expected fact. Its outcome rules
mirror ``ledger.Placement``:

* ``EMITTED`` needs ``resource_type`` and ``fhir_path``, and no reason.
* Every other outcome needs a machine-readable ``reason_code``.
* ``EXCLUDED`` also needs a ``reason_rule``.

``resource_type`` stands where a resource reference will go: identity is not
derived until Milestone 4.

The golden set is a specification, written by hand before any code produces
it. Never change it to make this report pass.
"""

import argparse
import csv
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from foundation_sprint.ledger import PlacementStatus
from foundation_sprint.reconcilable import (
    FactKey,
    KeyColumns,
    ReconcilableUnits,
    reconcilable_units,
)
from foundation_sprint.reconciliation import ReconciliationError, assert_invariant
from foundation_sprint.source_csv import read_records

_REASON_CODE: Final = re.compile(r"[A-Z][A-Z0-9_]*")

EXPECTED_COLUMNS: Final = (
    "row",
    "source_system_id",
    "accession",
    "local_test_code",
    "repetition",
    "outcome",
    "resource_type",
    "fhir_path",
    "reason_code",
    "reason_rule",
    "case",
    "verified_by",
)

REPO: Final = Path(__file__).resolve().parents[2]


@dataclass(frozen=True, slots=True)
class FixtureSpec:
    """Everything needed to read one fixture and its golden set."""

    csv_path: Path
    expected_path: Path
    file: str
    source_system_id: str
    schema_id: str
    columns: tuple[str, ...]
    key_columns: KeyColumns


LAB_001: Final = FixtureSpec(
    csv_path=REPO / "fixtures" / "lab_001.csv",
    expected_path=REPO / "fixtures" / "lab_001.expected.csv",
    file="fixtures/lab_001.csv",
    source_system_id="DEMO_LIS",
    schema_id="lab_001",
    columns=(
        "PATIENT_ID",
        "ACC_NO",
        "TEST_CODE",
        "TEST_NAME",
        "RESULT_VAL",
        "RESULT_UNIT",
        "REF_RANGE",
        "COLL_DATE",
    ),
    key_columns=KeyColumns(
        accession="ACC_NO", local_test_code="TEST_CODE", patient="PATIENT_ID"
    ),
)


class GoldenSetError(ValueError):
    """The golden set file breaks its own rules."""


@dataclass(frozen=True, slots=True)
class ExpectedFact:
    """One row of a golden set: a fact and the outcome it must end in."""

    row: int
    key: FactKey
    outcome: PlacementStatus
    resource_type: str
    fhir_path: str
    reason_code: str
    reason_rule: str
    case: str
    verified_by: str


def _check_outcome(line: int, fact: ExpectedFact) -> None:
    where = f"golden set line {line}"
    if fact.outcome is PlacementStatus.EMITTED:
        if not fact.resource_type or not fact.fhir_path:
            raise GoldenSetError(f"{where}: EMITTED needs resource_type and fhir_path")
        if fact.reason_code or fact.reason_rule:
            raise GoldenSetError(f"{where}: EMITTED must have no reason")
        return
    if fact.resource_type or fact.fhir_path:
        raise GoldenSetError(
            f"{where}: {fact.outcome.value} must have no resource_type or fhir_path"
        )
    if _REASON_CODE.fullmatch(fact.reason_code) is None:
        raise GoldenSetError(
            f"{where}: {fact.outcome.value} needs a reason_code such as "
            f"'UNMAPPED_CODE', got {fact.reason_code!r}"
        )
    if fact.outcome is PlacementStatus.EXCLUDED and not fact.reason_rule:
        raise GoldenSetError(f"{where}: EXCLUDED needs a reason_rule")


def load_expected(path: Path) -> tuple[ExpectedFact, ...]:
    """Read a golden set. Raise ``GoldenSetError`` if it breaks its rules."""
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != EXPECTED_COLUMNS:
            raise GoldenSetError(
                f"{path.name}: columns are {reader.fieldnames!r}, "
                f"expected {list(EXPECTED_COLUMNS)!r}"
            )
        facts: list[ExpectedFact] = []
        for line, cells in enumerate(reader, start=2):
            try:
                outcome = PlacementStatus(cells["outcome"])
                row = int(cells["row"])
                repetition = int(cells["repetition"])
            except ValueError as error:
                raise GoldenSetError(f"golden set line {line}: {error}") from error
            fact = ExpectedFact(
                row=row,
                key=(
                    cells["source_system_id"],
                    cells["accession"],
                    cells["local_test_code"],
                    repetition,
                ),
                outcome=outcome,
                resource_type=cells["resource_type"],
                fhir_path=cells["fhir_path"],
                reason_code=cells["reason_code"],
                reason_rule=cells["reason_rule"],
                case=cells["case"],
                verified_by=cells["verified_by"].strip(),
            )
            _check_outcome(line, fact)
            facts.append(fact)
    repeated = [key for key, n in Counter(f.key for f in facts).items() if n > 1]
    if repeated:
        raise GoldenSetError(f"{path.name}: facts appear twice: {repeated}")
    return tuple(facts)


def load_units(spec: FixtureSpec) -> ReconcilableUnits:
    """Read a fixture and return its reconcilable units."""
    records = read_records(
        spec.csv_path,
        file=spec.file,
        source_system_id=spec.source_system_id,
        schema_id=spec.schema_id,
        expected_columns=spec.columns,
    )
    return reconcilable_units(records, spec.key_columns)


def _of(part: int, whole: int, noun: str = "facts") -> str:
    return f"{part} of {whole} {noun}"


def evaluate(
    spec: FixtureSpec,
    actual: Sequence[tuple[FactKey, PlacementStatus]] | None = None,
) -> tuple[str, bool]:
    """Compare the golden set with ``actual`` outcomes.

    Return the printed report and whether it passed. With ``actual`` left as
    ``None`` (no pipeline yet), it passes when the golden set agrees with the
    fixture's facts, and says that no outcome was compared.
    """
    units = load_units(spec)
    expected = load_expected(spec.expected_path)
    facts_in = [fact.key for fact in units.facts]
    total = units.fact_count
    expected_by_key = {fact.key: fact for fact in expected}
    actual_by_key = dict(actual) if actual is not None else {}
    passed = True

    lines = [f"Evaluation: {spec.file} against {spec.expected_path.name}", ""]
    header = f"{'row':>3}  {'accession':<16} {'code':<8} {'rep':>3}  {'expected':<12} {'actual':<12} result"
    lines += [header, "-" * len(header)]
    matches = 0
    for fact in units.facts:
        want = expected_by_key.get(fact.key)
        got = actual_by_key.get(fact.key)
        want_text = want.outcome.value if want else "(none)"
        got_text = got.value if got else "-"
        if want is None:
            result, passed = "NOT IN GOLDEN SET", False
        elif actual is None:
            result = "not compared"
        elif got is None:
            result, passed = "NO OUTCOME", False
        elif got is want.outcome:
            result, matches = "MATCH", matches + 1
        else:
            result, passed = "MISMATCH", False
        lines.append(
            f"{fact.record.row:>3}  {fact.unit.accession:<16} {fact.unit.local_code:<8} "
            f"{fact.unit.repetition:>3}  {want_text:<12} {got_text:<12} {result}"
        )
    for quarantine in units.quarantined:
        lines.append(
            f"{quarantine.coordinates.row:>3}  key quarantined: {quarantine.reason.value} "
            f"at column {quarantine.coordinates.column}"
        )

    known = set(facts_in)
    only_expected = [key for key in expected_by_key if key not in known]
    if only_expected:
        passed = False

    expected_counts = Counter(fact.outcome for fact in expected)
    verified = sum(1 for fact in expected if fact.verified_by)

    lines += ["", "Summary"]
    lines.append(f"  Facts in fixture:            {total}")
    lines.append(f"  Facts with an identity:      {_of(len(units.facts), total)}")
    lines.append(f"  Key quarantines:             {_of(len(units.quarantined), total)}")
    lines.append(f"  Facts in golden set:         {_of(len(expected), total)}")
    if only_expected:
        lines.append(f"  Golden facts not in fixture: {only_expected}")
    lines.append(f"  Golden rows hand-verified:   {_of(verified, len(expected), 'golden rows')}")
    lines.append(
        "  Expected outcomes:           "
        + ", ".join(
            f"{status.value} {_of(expected_counts.get(status, 0), len(expected))}"
            for status in PlacementStatus
        )
    )
    try:
        report = assert_invariant(
            [fact.key for fact in expected],
            [(f.key, f.outcome) for f in expected],
            [q.coordinates for q in units.quarantined],
        )
        lines.append(f"  Invariant, golden set:       holds ({report.equation()})")
    except ReconciliationError as error:
        passed = False
        lines.append(f"  Invariant, golden set:       FAILS: {error}")

    if actual is None:
        lines.append(f"  Actual outcomes:             {_of(0, total)} (no pipeline output yet)")
        lines.append("  Outcome matches:             not computed: nothing to compare")
    else:
        lines.append(f"  Actual outcomes:             {_of(len(actual_by_key), total)}")
        lines.append(f"  Outcome matches:             {_of(matches, total)}")
        try:
            report = assert_invariant(
                facts_in, actual, [q.coordinates for q in units.quarantined]
            )
            lines.append(f"  Invariant, actual:           holds ({report.equation()})")
        except ReconciliationError as error:
            passed = False
            lines.append(f"  Invariant, actual:           FAILS: {error}")

    lines += ["", "PASS" if passed else "FAIL"]
    return "\n".join(lines), passed


def load_actual(path: Path) -> list[tuple[FactKey, PlacementStatus]]:
    """Read actual outcomes from a CSV in the golden set's format."""
    return [(fact.key, fact.outcome) for fact in load_expected(path)]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--actual",
        type=Path,
        help="CSV of actual outcomes, in the golden set's format. Omit before Milestone 6.",
    )
    args = parser.parse_args(argv)
    actual = load_actual(args.actual) if args.actual else None
    text, passed = evaluate(LAB_001, actual)
    print(text)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
