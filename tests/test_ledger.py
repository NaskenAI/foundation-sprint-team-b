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
SYSTEM = "LIS_EXAMPLE"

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
        source_system_id=SYSTEM,
        accession="ACC-2026-114872",
        local_code="LAB0231",
        repetition=repetition,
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
        source_system_id=SYSTEM,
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
        source_system_id=SYSTEM,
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


def test_reconcilable_unit_holds_the_four_key_parts() -> None:
    unit = ReconcilableUnit(
        source_system_id=SYSTEM, accession="ACC-1", local_code="lab0231", repetition=2
    )

    assert (unit.source_system_id, unit.accession, unit.local_code, unit.repetition) == (
        SYSTEM,
        "ACC-1",
        "lab0231",
        2,
    )


def test_same_accession_from_two_systems_is_two_units() -> None:
    other = dataclasses.replace(make_unit(), source_system_id="OTHER_LIS")
    assert other != make_unit()


def unit_with(part: str, text: str) -> ReconcilableUnit:
    parts = {"source_system_id": SYSTEM, "accession": "ACC-1", "local_code": "LAB0231"}
    parts[part] = text
    return ReconcilableUnit(
        parts["source_system_id"], parts["accession"], parts["local_code"], 1
    )


@pytest.mark.parametrize("part", ["source_system_id", "accession", "local_code"])
@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_reconcilable_unit_refuses_a_blank_part(part: str, blank: str) -> None:
    """D7: a missing key part gets no unit, so a unit is never half empty."""
    with pytest.raises(ValueError, match="must not be blank"):
        unit_with(part, blank)


@pytest.mark.parametrize("part", ["source_system_id", "accession", "local_code"])
def test_reconcilable_unit_holds_trimmed_values_only(part: str) -> None:
    """D6: key parts are the trim@v1 values. The raw text is in SourceValue."""
    with pytest.raises(ValueError, match="trim@v1"):
        unit_with(part, " X ")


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


@pytest.mark.parametrize(
    "reason_code",
    [
        "MISSING_ACCESSION",
        "MISSING_TEST_CODE",
        "MISSING_PATIENT_ID",
        "ACCESSION_PATIENT_CONFLICT",
        "DUPLICATE_ROW",
    ],
)
def test_fact_with_no_unit_is_recorded_as_quarantined(reason_code: str) -> None:
    """A fact with no valid key is data, not a crash. It keeps its system,
    its exact source coordinates and its reason, with no unit and no fact id
    invented (D7)."""
    cell = SourceValue(
        raw="  ",
        normalized=None,
        normalization_rule="trim@v1",
        parse_status=ParseStatus.EMPTY,
        coordinates=SourceCoordinates(file=FILE, row=7, column="ACC_NO"),
    )
    entry = LedgerEntry(
        fact_id=None,
        source_system_id=SYSTEM,
        value=cell,
        reconcilable_unit=None,
        placement=Placement(status=PlacementStatus.QUARANTINED, reason_code=reason_code),
    )

    assert entry.reconcilable_unit is None
    assert entry.fact_id is None
    assert entry.source_system_id == SYSTEM
    assert entry.source_coordinates == SourceCoordinates(FILE, 7, "ACC_NO")
    assert entry.raw_value == "  "
    assert entry.placement.reason_code == reason_code


@pytest.mark.parametrize(
    "status",
    [
        PlacementStatus.EMITTED,
        PlacementStatus.LEDGER_ONLY,
        PlacementStatus.EXCLUDED,
    ],
)
def test_fact_with_no_unit_must_be_quarantined(status: PlacementStatus) -> None:
    """A missing natural key is quarantined. It never ends in another state."""
    placement = emitted() if status is PlacementStatus.EMITTED else not_emitted(status)

    with pytest.raises(ValueError, match="must be QUARANTINED"):
        LedgerEntry(
            fact_id=None,
            source_system_id=SYSTEM,
            value=make_value(),
            reconcilable_unit=None,
            placement=placement,
        )


@pytest.mark.parametrize("blank", BLANK_TEXT)
def test_entry_must_name_its_source_system(blank: Any) -> None:
    with pytest.raises(ValueError, match="source_system_id"):
        LedgerEntry(
            fact_id=None,
            source_system_id=blank,
            value=make_value(),
            reconcilable_unit=None,
            placement=not_emitted(PlacementStatus.QUARANTINED),
        )


def test_fact_with_no_unit_must_not_be_given_a_fact_id() -> None:
    """D7: no identity is created for a fact with no valid key. A made-up id
    would be one. The fact is found by its system and coordinates instead."""
    with pytest.raises(ValueError, match="has no fact_id"):
        LedgerEntry(
            fact_id="fct_example_0009",
            source_system_id=SYSTEM,
            value=make_value(),
            reconcilable_unit=None,
            placement=not_emitted(PlacementStatus.QUARANTINED),
        )


def test_fact_with_a_unit_must_be_given_a_fact_id() -> None:
    with pytest.raises(ValueError, match="fact_id must not be empty"):
        dataclasses.replace(make_entry(emitted()), fact_id=None)


def test_entry_system_must_match_its_unit() -> None:
    with pytest.raises(ValueError, match="does not match"):
        LedgerEntry(
            fact_id="fct_example_0008",
            source_system_id="OTHER_LIS",
            value=make_value(),
            reconcilable_unit=make_unit(),
            placement=emitted(),
        )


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
        source_system_id=SYSTEM,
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
    """The ledger never invents an id. A fact with a unit must be given one."""
    with pytest.raises(ValueError):
        dataclasses.replace(make_entry(emitted()), fact_id=fact_id)


def test_entry_is_immutable() -> None:
    entry = make_entry(emitted())

    with pytest.raises(AttributeError):
        setattr(entry, "fact_id", "fct_changed")

    with pytest.raises(AttributeError):
        setattr(entry.placement, "status", PlacementStatus.EXCLUDED)
