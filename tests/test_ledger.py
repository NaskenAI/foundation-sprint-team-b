"""Tests for the Source Fact Ledger.

Expected behaviour comes from the Milestone 2 sprint plan and CLAUDE.md, not
from the implementation. Do not change an expected value here to make a test
pass: change the code, or raise the question with the team.

Values come from the made-up example in the sprint plan. They are not patient
data.
"""

import dataclasses
from decimal import Decimal
from typing import Any

import pytest

from foundation_sprint.entities import ParseStatus, SourceCoordinates, SourceValue
from foundation_sprint.ledger import (
    LedgerEntry,
    MissingReasonError,
    Placement,
    PlacementStatus,
    ReconcilableUnit,
)

FILE = "fixture_1/lab_results.csv"

NOT_EMITTED = [
    PlacementStatus.LEDGER_ONLY,
    PlacementStatus.QUARANTINED,
    PlacementStatus.EXCLUDED,
]

BLANK_TEXT = [
    pytest.param(None, id="null"),
    pytest.param("", id="empty-string"),
    pytest.param("   ", id="spaces-only"),
]


def make_value(
    column: str = "RESULT_VAL", raw: str = " 5.2 mg/dL ", row: int = 1841
) -> SourceValue:
    return SourceValue(
        raw=raw,
        normalized=Decimal("5.2"),
        normalization_rule="trim+parse_decimal@v3",
        parse_status=ParseStatus.PARSED,
        coordinates=SourceCoordinates(file=FILE, row=row, column=column),
    )


def make_unit(repetition: int = 1) -> ReconcilableUnit:
    return ReconcilableUnit(
        accession="ACC-2026-114872", local_code="LAB0231", repetition=repetition
    )


def emitted() -> Placement:
    return Placement(
        status=PlacementStatus.EMITTED,
        resource_ref="Observation/obs-example-1",
        fhir_path="Observation.valueQuantity.value",
    )


def not_emitted(status: PlacementStatus) -> Placement:
    """A valid placement for one of the three states that are not EMITTED."""
    return Placement(
        status=status,
        reason_code="EXAMPLE_REASON",
        reason_rule="example_rule@v1" if status is PlacementStatus.EXCLUDED else None,
    )


def make_entry(placement: Placement) -> LedgerEntry:
    return LedgerEntry(
        fact_id="fct_example_0001",
        value=make_value(),
        reconcilable_unit=make_unit(),
        placement=placement,
    )


# --- The four placement states ------------------------------------------------


def test_exactly_four_placement_states_exist() -> None:
    assert [status.value for status in PlacementStatus] == [
        "EMITTED",
        "LEDGER_ONLY",
        "QUARANTINED",
        "EXCLUDED",
    ]


def test_emitted_entry_records_where_the_fact_went() -> None:
    entry = make_entry(emitted())

    assert entry.placement.status is PlacementStatus.EMITTED
    assert entry.placement.resource_ref == "Observation/obs-example-1"
    assert entry.placement.fhir_path == "Observation.valueQuantity.value"
    assert entry.placement.reason_code is None


@pytest.mark.parametrize("status", NOT_EMITTED)
def test_each_state_that_is_not_emitted_can_be_represented(
    status: PlacementStatus,
) -> None:
    entry = make_entry(not_emitted(status))

    assert entry.placement.status is status
    assert entry.placement.reason_code == "EXAMPLE_REASON"
    assert entry.placement.resource_ref is None
    assert entry.placement.fhir_path is None


def test_ledger_only_entry_keeps_the_fact_and_says_why_it_has_no_home() -> None:
    """LEDGER_ONLY: the source said something real and no base R4 element fits.

    The fact is preserved with its coordinates, raw value and a reason. It is
    a knowledge gap to review, not data loss.
    """
    value = SourceValue(
        raw=" J. Example ",
        normalized="J. Example",
        normalization_rule="trim@v1",
        parse_status=ParseStatus.PARSED,
        coordinates=SourceCoordinates(file=FILE, row=1841, column="PERFORMING_TECH"),
    )
    entry = LedgerEntry(
        fact_id="fct_example_0002",
        value=value,
        reconcilable_unit=make_unit(),
        placement=Placement(
            status=PlacementStatus.LEDGER_ONLY,
            reason_code="NO_BASE_R4_ELEMENT",
            reason="no base R4 element for source column PERFORMING_TECH",
        ),
    )

    assert entry.placement.status is PlacementStatus.LEDGER_ONLY
    assert entry.placement.reason_code == "NO_BASE_R4_ELEMENT"
    assert entry.placement.reason == (
        "no base R4 element for source column PERFORMING_TECH"
    )
    assert entry.placement.resource_ref is None
    assert entry.placement.fhir_path is None
    assert entry.raw_value == " J. Example "
    assert entry.source_coordinates.column == "PERFORMING_TECH"


@pytest.mark.parametrize(
    "status",
    [
        pytest.param("PLACED", id="a-fifth-state"),
        pytest.param("EXCLUDED", id="real-name-as-text"),
        pytest.param(None, id="null"),
        pytest.param(1, id="number"),
    ],
)
def test_status_that_is_not_a_placement_status_is_rejected(status: Any) -> None:
    """Entries built from a file are not checked by mypy, so the code checks."""
    with pytest.raises(ValueError):
        Placement(
            status=status,
            resource_ref="Observation/obs-example-1",
            fhir_path="Observation.valueQuantity.value",
            reason_code="EXAMPLE_REASON",
            reason_rule="example_rule@v1",
        )


# --- A reason is mandatory unless the fact was emitted ------------------------


@pytest.mark.parametrize("status", NOT_EMITTED)
@pytest.mark.parametrize("reason_code", BLANK_TEXT)
def test_placement_without_a_reason_code_raises_unless_emitted(
    status: PlacementStatus, reason_code: str | None
) -> None:
    """The control this milestone asks for. It must raise, never warn."""
    with pytest.raises(MissingReasonError):
        Placement(
            status=status,
            reason_code=reason_code,
            reason="free text alone is not a reason code",
            reason_rule="example_rule@v1",
        )


def test_emitted_placement_needs_no_reason() -> None:
    placement = emitted()

    assert placement.reason_code is None
    assert placement.reason is None


def test_missing_reason_error_is_a_value_error() -> None:
    assert issubclass(MissingReasonError, ValueError)


@pytest.mark.parametrize(
    "reason_code",
    [
        pytest.param("no base R4 element", id="free-text"),
        pytest.param("no_base_r4_element", id="lower-case"),
        pytest.param("NO-BASE-R4", id="hyphens"),
        pytest.param(" NO_BASE_R4_ELEMENT", id="padded"),
        pytest.param("4_REASONS", id="starts-with-digit"),
    ],
)
def test_reason_code_must_be_machine_readable(reason_code: str) -> None:
    with pytest.raises(ValueError):
        Placement(status=PlacementStatus.LEDGER_ONLY, reason_code=reason_code)


# --- Other placement rules ----------------------------------------------------


@pytest.mark.parametrize("field", ["resource_ref", "fhir_path"])
@pytest.mark.parametrize("value", BLANK_TEXT)
def test_emitted_placement_must_name_its_resource_and_path(
    field: str, value: str | None
) -> None:
    changes: dict[str, Any] = {field: value}

    with pytest.raises(ValueError):
        dataclasses.replace(emitted(), **changes)


@pytest.mark.parametrize("status", NOT_EMITTED)
@pytest.mark.parametrize("field", ["resource_ref", "fhir_path"])
def test_fact_that_was_not_emitted_cannot_claim_a_place_in_the_output(
    status: PlacementStatus, field: str
) -> None:
    changes: dict[str, Any] = {field: "Observation/obs-example-1"}

    with pytest.raises(ValueError):
        dataclasses.replace(not_emitted(status), **changes)


@pytest.mark.parametrize("reason_rule", BLANK_TEXT)
def test_excluded_placement_must_name_the_rule_that_excluded_it(
    reason_rule: str | None,
) -> None:
    with pytest.raises(ValueError):
        Placement(
            status=PlacementStatus.EXCLUDED,
            reason_code="EXAMPLE_REASON",
            reason_rule=reason_rule,
        )


# --- The reconcilable unit ----------------------------------------------------


def test_reconcilable_unit_keeps_its_parts_exactly_as_authored() -> None:
    unit = ReconcilableUnit(accession=" ACC-1 ", local_code="lab0231", repetition=2)

    assert unit.accession == " ACC-1 "
    assert unit.local_code == "lab0231"
    assert unit.repetition == 2


def test_repetitions_of_the_same_accession_and_code_are_different_units() -> None:
    assert make_unit(repetition=1) != make_unit(repetition=2)
    assert make_unit(repetition=1) == make_unit(repetition=1)


@pytest.mark.parametrize("repetition", [0, -1])
def test_repetition_counts_from_one(repetition: int) -> None:
    with pytest.raises(ValueError):
        make_unit(repetition=repetition)


@pytest.mark.parametrize(
    "repetition",
    [
        pytest.param(True, id="boolean"),
        pytest.param(1.5, id="fraction"),
        pytest.param("1", id="text"),
    ],
)
def test_repetition_must_be_a_whole_number(repetition: Any) -> None:
    with pytest.raises(ValueError):
        make_unit(repetition=repetition)


def test_fact_with_a_blank_accession_can_still_be_recorded_as_quarantined() -> None:
    """A missing natural key is data, not a crash: the fact is quarantined."""
    entry = LedgerEntry(
        fact_id="fct_example_0003",
        value=make_value(),
        reconcilable_unit=ReconcilableUnit(
            accession="", local_code="LAB0231", repetition=1
        ),
        placement=Placement(
            status=PlacementStatus.QUARANTINED, reason_code="MISSING_ACCESSION"
        ),
    )

    assert entry.reconcilable_unit.accession == ""
    assert entry.placement.status is PlacementStatus.QUARANTINED


@pytest.mark.parametrize(
    "status",
    [
        PlacementStatus.EMITTED,
        PlacementStatus.LEDGER_ONLY,
        PlacementStatus.EXCLUDED,
    ],
)
@pytest.mark.parametrize(
    ("accession", "local_code"),
    [
        pytest.param("", "LAB0231", id="empty-accession"),
        pytest.param("   ", "LAB0231", id="spaces-only-accession"),
        pytest.param("ACC-2026-114872", "", id="empty-local-code"),
        pytest.param("ACC-2026-114872", "\t", id="tab-only-local-code"),
    ],
)
def test_fact_with_a_blank_natural_key_must_be_quarantined(
    status: PlacementStatus, accession: str, local_code: str
) -> None:
    """A missing natural key is quarantined. It never ends in another state."""
    placement = (
        emitted() if status is PlacementStatus.EMITTED else not_emitted(status)
    )

    with pytest.raises(ValueError):
        LedgerEntry(
            fact_id="fct_example_0005",
            value=make_value(),
            reconcilable_unit=ReconcilableUnit(
                accession=accession, local_code=local_code, repetition=1
            ),
            placement=placement,
        )


def test_fact_with_a_blank_local_code_can_be_recorded_as_quarantined() -> None:
    entry = LedgerEntry(
        fact_id="fct_example_0006",
        value=make_value(),
        reconcilable_unit=ReconcilableUnit(
            accession="ACC-2026-114872", local_code="", repetition=1
        ),
        placement=Placement(
            status=PlacementStatus.QUARANTINED, reason_code="MISSING_LOCAL_CODE"
        ),
    )

    assert entry.reconcilable_unit.local_code == ""
    assert entry.placement.status is PlacementStatus.QUARANTINED


# --- The ledger entry ---------------------------------------------------------


def test_entry_keeps_raw_and_normalised_values_together() -> None:
    entry = make_entry(emitted())

    assert entry.raw_value == " 5.2 mg/dL "
    assert entry.normalized_value == Decimal("5.2")
    assert entry.normalization_rule == "trim+parse_decimal@v3"


def test_entry_records_exact_source_coordinates() -> None:
    entry = make_entry(emitted())

    assert entry.source_coordinates == SourceCoordinates(
        file=FILE, row=1841, column="RESULT_VAL"
    )


def test_entry_for_a_value_that_failed_to_parse_keeps_the_raw_text() -> None:
    value = SourceValue(
        raw="5,2 mg per dL??",
        normalized=None,
        normalization_rule="trim+parse_decimal@v3",
        parse_status=ParseStatus.FAILED,
        coordinates=SourceCoordinates(file=FILE, row=7, column="RESULT_VAL"),
    )
    entry = LedgerEntry(
        fact_id="fct_example_0004",
        value=value,
        reconcilable_unit=make_unit(),
        placement=Placement(
            status=PlacementStatus.QUARANTINED, reason_code="UNPARSEABLE_VALUE"
        ),
    )

    assert entry.raw_value == "5,2 mg per dL??"
    assert entry.normalized_value is None


@pytest.mark.parametrize("fact_id", ["", "   "])
def test_entry_must_be_given_a_fact_id(fact_id: str) -> None:
    """The ledger never invents an id. One must be supplied."""
    with pytest.raises(ValueError):
        dataclasses.replace(make_entry(emitted()), fact_id=fact_id)


def test_entry_is_immutable() -> None:
    entry = make_entry(emitted())

    with pytest.raises(AttributeError):
        setattr(entry, "fact_id", "fct_changed")

    with pytest.raises(AttributeError):
        setattr(entry.placement, "status", PlacementStatus.EXCLUDED)
