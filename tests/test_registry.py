"""Tests for the dataset registry.

Expected behaviour comes from the Milestone 1 registry specification
(docs/dataset-registry.md), not from the implementation. Do not change an
expected value here to make a test pass: change the code, or raise the
question with the team.

All data in this file is synthetic. No real patient data, de-identified or
otherwise, may be used in tests.
"""

from collections.abc import Mapping

import pytest

from foundation_sprint.registry import (
    Classification,
    DatasetRegistrationError,
    DatasetRegistry,
    DuplicateDatasetError,
    InvalidValueError,
    MissingFieldError,
    MissingProvenanceError,
    UnknownFieldError,
    Visibility,
)

ALL_FIELDS = (
    "dataset_id",
    "classification",
    "source",
    "provenance",
    "permission",
    "visibility",
)

# The four ways the specification says a value can be "missing".
ABSENT = object()
MISSING_VALUES = [
    pytest.param(ABSENT, id="absent"),
    pytest.param(None, id="null"),
    pytest.param("", id="empty-string"),
    pytest.param("   ", id="spaces-only"),
    pytest.param("\t\n", id="tab-and-newline-only"),
    # No-break space and em space: whitespace, but not ASCII whitespace.
    pytest.param("  ", id="unicode-whitespace-only"),
]

NON_TEXT_VALUES = [
    pytest.param(42, id="number"),
    pytest.param(["text in a list"], id="list"),
    pytest.param(True, id="boolean"),
]


@pytest.fixture
def valid_fields() -> dict[str, object]:
    """The valid example from the specification. Synthetic."""
    return {
        "dataset_id": "ds_example_001",
        "classification": "SYNTHETIC",
        "source": "Synthea",
        "provenance": (
            "Generated with Synthea v3.2.0 on 2026-12-01 by Team B. "
            "20 lab result rows."
        ),
        "permission": (
            "Team-generated synthetic data. Use permitted for development "
            "and testing in this project. Redistribution not reviewed."
        ),
        "visibility": "INTERNAL",
    }


@pytest.fixture
def registry() -> DatasetRegistry:
    return DatasetRegistry()


def with_value(
    fields: Mapping[str, object], field: str, value: object
) -> dict[str, object]:
    """Copy ``fields`` with one field replaced, or removed when ABSENT."""
    changed = dict(fields)
    if value is ABSENT:
        del changed[field]
    else:
        changed[field] = value
    return changed


def assert_empty(registry: DatasetRegistry) -> None:
    assert len(registry) == 0
    assert registry.entries() == ()


# --- Valid registration ------------------------------------------------------


def test_valid_dataset_is_registered_and_can_be_looked_up(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    returned = registry.register_dataset(valid_fields)

    assert "ds_example_001" in registry
    assert len(registry) == 1
    assert registry.get("ds_example_001") == returned
    assert registry.entries() == (returned,)


def test_registered_entry_preserves_every_field_exactly_as_submitted(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    entry = registry.register_dataset(valid_fields)

    assert entry.dataset_id == valid_fields["dataset_id"]
    assert entry.classification is Classification.SYNTHETIC
    assert entry.classification.value == valid_fields["classification"]
    assert entry.source == valid_fields["source"]
    assert entry.provenance == valid_fields["provenance"]
    assert entry.permission == valid_fields["permission"]
    assert entry.visibility is Visibility.INTERNAL
    assert entry.visibility.value == valid_fields["visibility"]


def test_surrounding_whitespace_in_a_value_is_not_trimmed(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    padded = "  Generated with Synthea v3.2.0.  "

    entry = registry.register_dataset(with_value(valid_fields, "provenance", padded))

    assert entry.provenance == padded


@pytest.mark.parametrize("visibility", ["PUBLIC", "INTERNAL"])
def test_each_allowed_visibility_is_accepted(
    registry: DatasetRegistry, valid_fields: dict[str, object], visibility: str
) -> None:
    entry = registry.register_dataset(
        with_value(valid_fields, "visibility", visibility)
    )

    assert entry.visibility.value == visibility


def test_registered_entry_is_immutable(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    entry = registry.register_dataset(valid_fields)

    with pytest.raises(AttributeError):
        setattr(entry, "provenance", "changed after registration")

    assert registry.get("ds_example_001").provenance == valid_fields["provenance"]


def test_changing_the_submitted_mapping_afterwards_does_not_change_the_entry(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    original_provenance = valid_fields["provenance"]
    registry.register_dataset(valid_fields)

    valid_fields["provenance"] = ""

    assert registry.get("ds_example_001").provenance == original_provenance


# --- Provenance: the control this milestone exists for -----------------------


@pytest.mark.parametrize("provenance", MISSING_VALUES)
def test_dataset_without_provenance_cannot_be_registered(
    registry: DatasetRegistry, valid_fields: dict[str, object], provenance: object
) -> None:
    """No recorded provenance means no registration.

    This is the code-level control behind the data rule "No real patient
    data. Not de-identified. Not for testing." It must raise. If this test
    is ever made to pass by accepting the dataset with a warning, a default
    or a placeholder, the change is wrong and the test is doing its job.
    """
    fields = with_value(valid_fields, "provenance", provenance)

    with pytest.raises(MissingProvenanceError) as raised:
        registry.register_dataset(fields)

    assert raised.value.field == "provenance"
    assert "ds_example_001" not in registry
    assert_empty(registry)


def test_missing_provenance_error_is_a_registration_error() -> None:
    assert issubclass(MissingProvenanceError, MissingFieldError)
    assert issubclass(MissingProvenanceError, DatasetRegistrationError)


@pytest.mark.parametrize(
    "provenance",
    [
        pytest.param(42, id="number"),
        pytest.param(["Synthea v3.2.0"], id="list"),
        pytest.param({"generator": "Synthea"}, id="mapping"),
        pytest.param(True, id="boolean"),
    ],
)
def test_provenance_that_is_not_text_is_rejected(
    registry: DatasetRegistry, valid_fields: dict[str, object], provenance: object
) -> None:
    fields = with_value(valid_fields, "provenance", provenance)

    with pytest.raises(InvalidValueError) as raised:
        registry.register_dataset(fields)

    assert raised.value.field == "provenance"
    assert_empty(registry)


# --- Every field is required --------------------------------------------------


@pytest.mark.parametrize("field", ALL_FIELDS)
@pytest.mark.parametrize("value", MISSING_VALUES)
def test_missing_required_field_is_rejected_and_named_in_the_error(
    registry: DatasetRegistry,
    valid_fields: dict[str, object],
    field: str,
    value: object,
) -> None:
    fields = with_value(valid_fields, field, value)

    with pytest.raises(MissingFieldError) as raised:
        registry.register_dataset(fields)

    assert raised.value.field == field
    assert field in str(raised.value)
    assert_empty(registry)


@pytest.mark.parametrize("field", ALL_FIELDS)
@pytest.mark.parametrize("value", NON_TEXT_VALUES)
def test_field_that_is_not_text_is_rejected_and_named_in_the_error(
    registry: DatasetRegistry,
    valid_fields: dict[str, object],
    field: str,
    value: object,
) -> None:
    fields = with_value(valid_fields, field, value)

    with pytest.raises(InvalidValueError) as raised:
        registry.register_dataset(fields)

    assert raised.value.field == field
    assert_empty(registry)


def test_empty_submission_is_rejected(registry: DatasetRegistry) -> None:
    with pytest.raises(MissingFieldError):
        registry.register_dataset({})

    assert_empty(registry)


# --- Allowed values -----------------------------------------------------------


@pytest.mark.parametrize(
    "classification",
    [
        pytest.param("DEIDENTIFIED", id="de-identified"),
        pytest.param("REAL", id="real"),
        pytest.param("PATIENT", id="patient"),
        pytest.param("synthetic", id="wrong-case"),
        pytest.param(" SYNTHETIC ", id="padded"),
    ],
)
def test_classification_other_than_synthetic_is_rejected(
    registry: DatasetRegistry,
    valid_fields: dict[str, object],
    classification: object,
) -> None:
    """There is no classification for real or de-identified patient data."""
    fields = with_value(valid_fields, "classification", classification)

    with pytest.raises(InvalidValueError) as raised:
        registry.register_dataset(fields)

    assert raised.value.field == "classification"
    assert_empty(registry)


def test_synthetic_is_the_only_classification_that_exists() -> None:
    assert [member.value for member in Classification] == ["SYNTHETIC"]


def test_public_and_internal_are_the_only_visibilities_that_exist() -> None:
    assert [member.value for member in Visibility] == ["PUBLIC", "INTERNAL"]


def test_first_failing_field_in_field_order_is_the_one_reported(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    """Classification is checked before provenance, and only one error is raised."""
    fields = with_value(
        with_value(valid_fields, "classification", "DEIDENTIFIED"),
        "provenance",
        ABSENT,
    )

    with pytest.raises(InvalidValueError) as raised:
        registry.register_dataset(fields)

    assert raised.value.field == "classification"
    assert_empty(registry)


@pytest.mark.parametrize(
    "visibility",
    [
        pytest.param("PRIVATE", id="unknown-value"),
        pytest.param("public", id="wrong-case"),
        pytest.param("INTERNAL ", id="padded"),
        pytest.param(1, id="number"),
    ],
)
def test_visibility_outside_the_allowed_values_is_rejected(
    registry: DatasetRegistry, valid_fields: dict[str, object], visibility: object
) -> None:
    fields = with_value(valid_fields, "visibility", visibility)

    with pytest.raises(InvalidValueError) as raised:
        registry.register_dataset(fields)

    assert raised.value.field == "visibility"
    assert_empty(registry)


def test_unknown_field_is_rejected_rather_than_silently_dropped(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    fields = with_value(valid_fields, "owner", "Team B")

    with pytest.raises(UnknownFieldError) as raised:
        registry.register_dataset(fields)

    assert raised.value.field == "owner"
    assert_empty(registry)


# --- Duplicate identifiers ----------------------------------------------------


def test_duplicate_dataset_id_is_rejected_and_first_entry_is_unchanged(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    first = registry.register_dataset(valid_fields)
    second = with_value(valid_fields, "provenance", "A different description.")

    with pytest.raises(DuplicateDatasetError) as raised:
        registry.register_dataset(second)

    assert raised.value.field == "dataset_id"
    assert len(registry) == 1
    assert registry.get("ds_example_001") == first
    assert registry.get("ds_example_001").provenance == valid_fields["provenance"]


def test_identical_resubmission_is_still_a_duplicate(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    registry.register_dataset(valid_fields)

    with pytest.raises(DuplicateDatasetError):
        registry.register_dataset(dict(valid_fields))

    assert len(registry) == 1


def test_dataset_ids_are_compared_exactly_as_given(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    registry.register_dataset(valid_fields)

    registry.register_dataset(with_value(valid_fields, "dataset_id", "DS_EXAMPLE_001"))

    assert len(registry) == 2
    assert "ds_example_001" in registry
    assert "DS_EXAMPLE_001" in registry


# --- Registry integrity -------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("provenance", ABSENT, id="missing-provenance"),
        pytest.param("provenance", "   ", id="blank-provenance"),
        pytest.param("classification", "DEIDENTIFIED", id="bad-classification"),
        pytest.param("visibility", "PRIVATE", id="bad-visibility"),
        pytest.param("permission", "", id="missing-permission"),
        pytest.param("dataset_id", "ds_example_001", id="duplicate-id"),
    ],
)
def test_failed_registration_leaves_existing_entries_untouched(
    registry: DatasetRegistry,
    valid_fields: dict[str, object],
    field: str,
    value: object,
) -> None:
    existing = registry.register_dataset(valid_fields)
    before = registry.entries()
    rejected = with_value(
        with_value(valid_fields, "dataset_id", "ds_example_002"), field, value
    )

    with pytest.raises(DatasetRegistrationError):
        registry.register_dataset(rejected)

    assert registry.entries() == before
    assert registry.entries() == (existing,)
    assert "ds_example_002" not in registry


def test_registries_do_not_share_entries(valid_fields: dict[str, object]) -> None:
    first = DatasetRegistry()
    second = DatasetRegistry()

    first.register_dataset(valid_fields)

    assert len(first) == 1
    assert_empty(second)


def test_entries_are_returned_in_registration_order(
    registry: DatasetRegistry, valid_fields: dict[str, object]
) -> None:
    ids = ["ds_c", "ds_a", "ds_b"]
    for dataset_id in ids:
        registry.register_dataset(with_value(valid_fields, "dataset_id", dataset_id))

    assert [entry.dataset_id for entry in registry.entries()] == ids


def test_looking_up_an_unregistered_dataset_raises_key_error(
    registry: DatasetRegistry,
) -> None:
    with pytest.raises(KeyError):
        registry.get("ds_never_registered")
