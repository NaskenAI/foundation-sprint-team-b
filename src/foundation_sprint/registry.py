"""Dataset registry: the record of every dataset this project uses.

The registry is the code-level control behind the data rule in CLAUDE.md:
"No real patient data. Not de-identified. Not for testing." A policy document
is advice; a registration function that refuses is a control.

Two properties carry that control:

* A dataset without recorded provenance cannot be registered. Registration
  raises ``MissingProvenanceError``. It is never a warning, a default or a
  nullable field.
* ``Classification`` has no member for real or de-identified patient data, so
  such a dataset cannot be expressed, let alone registered.

The field definitions and registration rules are specified in
``docs/dataset-registry.md``. This module implements that specification and
must be changed together with it.

The registry validates what is declared about a dataset. It does not inspect
the dataset's contents, and it does not restrict access to it.
"""

import enum
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final


class Classification(enum.Enum):
    """The kind of data a dataset contains.

    ``SYNTHETIC`` is deliberately the only member. Do not add a member for
    real or de-identified patient data: that data is prohibited.
    """

    SYNTHETIC = "SYNTHETIC"


class Visibility(enum.Enum):
    """Who may access or view a dataset. Says nothing about reuse rights."""

    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"


FIELD_NAMES: Final = (
    "dataset_id",
    "classification",
    "source",
    "provenance",
    "permission",
    "visibility",
)


class DatasetRegistrationError(Exception):
    """A dataset was refused. ``field`` names the field that failed."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


class MissingFieldError(DatasetRegistrationError):
    """A required field is absent, null, empty or whitespace-only."""

    def __init__(self, field: str) -> None:
        super().__init__(field, f"{field} is missing: every field is required")


class MissingProvenanceError(MissingFieldError):
    """The dataset has no recorded provenance, so it cannot be registered."""

    def __init__(self) -> None:
        super().__init__("provenance")


class InvalidValueError(DatasetRegistrationError):
    """A field has the wrong type, or a value outside its allowed values."""


class UnknownFieldError(DatasetRegistrationError):
    """The submission has a field the registry does not define.

    It is refused rather than dropped, so that nothing submitted is
    discarded silently.
    """

    def __init__(self, field: str) -> None:
        super().__init__(field, f"{field} is not a registry field")


class DuplicateDatasetError(DatasetRegistrationError):
    """The dataset id is already registered. Entries are never overwritten."""

    def __init__(self, dataset_id: str) -> None:
        super().__init__(
            "dataset_id", f"dataset_id {dataset_id!r} is already registered"
        )


@dataclass(frozen=True, slots=True)
class DatasetEntry:
    """One validated registry entry. Text is kept exactly as submitted."""

    dataset_id: str
    classification: Classification
    source: str
    provenance: str
    permission: str
    visibility: Visibility


def _missing(field: str) -> MissingFieldError:
    if field == "provenance":
        return MissingProvenanceError()
    return MissingFieldError(field)


def _require_text(fields: Mapping[str, object], field: str) -> str:
    """Return the field's text unchanged, or raise if it is missing."""
    value = fields.get(field)
    if value is None:
        raise _missing(field)
    if not isinstance(value, str):
        raise InvalidValueError(
            field, f"{field} must be text, got {type(value).__name__}"
        )
    if value.strip() == "":
        raise _missing(field)
    return value


def _require_allowed[E: enum.Enum](
    fields: Mapping[str, object], field: str, allowed: type[E]
) -> E:
    """Return the member whose value matches the field's text exactly."""
    text = _require_text(fields, field)
    for member in allowed:
        if member.value == text:
            return member
    allowed_values = ", ".join(member.value for member in allowed)
    raise InvalidValueError(
        field, f"{field} must be one of: {allowed_values}. Got {text!r}"
    )


def validate_dataset(fields: Mapping[str, object]) -> DatasetEntry:
    """Check a submission against the specification and build its entry.

    Raises a ``DatasetRegistrationError`` for the first rule that fails.
    Fields are checked in the order of ``FIELD_NAMES``. Nothing is trimmed,
    re-cased, defaulted or guessed.

    Every value must be submitted as text: pass ``"SYNTHETIC"``, not
    ``Classification.SYNTHETIC``. An enum member is refused as not text.
    """
    for name in fields:
        if name not in FIELD_NAMES:
            raise UnknownFieldError(name)
    return DatasetEntry(
        dataset_id=_require_text(fields, "dataset_id"),
        classification=_require_allowed(fields, "classification", Classification),
        source=_require_text(fields, "source"),
        provenance=_require_text(fields, "provenance"),
        permission=_require_text(fields, "permission"),
        visibility=_require_allowed(fields, "visibility", Visibility),
    )


class DatasetRegistry:
    """In-memory registry. Entries live only as long as the process.

    ``register_dataset`` is the only way to add an entry. There is no
    operation to update or remove one.
    """

    def __init__(self) -> None:
        self._entries: dict[str, DatasetEntry] = {}

    def register_dataset(self, fields: Mapping[str, object]) -> DatasetEntry:
        """Validate a submission and store it. Raise if it is refused.

        The whole submission is validated before anything is stored, so a
        refused registration leaves the registry exactly as it was.
        """
        entry = validate_dataset(fields)
        if entry.dataset_id in self._entries:
            raise DuplicateDatasetError(entry.dataset_id)
        self._entries[entry.dataset_id] = entry
        return entry

    def get(self, dataset_id: str) -> DatasetEntry:
        """Return the entry for ``dataset_id``. Raise ``KeyError`` if none."""
        return self._entries[dataset_id]

    def entries(self) -> tuple[DatasetEntry, ...]:
        """Return every entry, in the order they were registered."""
        return tuple(self._entries.values())

    def __contains__(self, dataset_id: object) -> bool:
        return dataset_id in self._entries

    def __len__(self) -> int:
        return len(self._entries)
