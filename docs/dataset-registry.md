# Dataset registry

The dataset registry is the record of every dataset this project uses, such as fixtures and other test data. Each dataset has exactly one entry.

The registry is the control behind the data rule in `CLAUDE.md`: "No real patient data. Not de-identified. Not for testing." A dataset that does not satisfy this document cannot be registered.

This is the Milestone 1 specification. It defines the entry, its fields and the registration rules. It does not define the implementation.

## Registry entry

An entry is a dataset ID plus five fields: `classification`, `source`, `provenance`, `permission` and `visibility`.

Rules for every field, including the ID:

- Every field is required. No field has a default value.
- A value is **missing** if it is absent, null, an empty string, or a string that contains only whitespace.
- Values are stored exactly as submitted. The registry does not trim, re-case or otherwise change them.
- Where a field has allowed values, the value must match one of them exactly, including case.

## Fields

### `dataset_id`

- **Definition:** The unique identifier by which the rest of the project refers to the dataset.
- **Format:** Non-empty string, for example `ds_example_001`.
- **Validation:** Must not be missing. Must not already exist in the registry. IDs are compared exactly as given.

### `classification`

- **Definition:** The kind of data the dataset contains, as declared by whoever registers it.
- **Format:** One allowed value. For this milestone the only allowed value is `SYNTHETIC`: data created by a generator and not derived from the records of real patients.
- **Validation:** Must not be missing. Any value other than `SYNTHETIC` is rejected.

Real patient data and de-identified patient data are prohibited. No classification value exists for either, so such a dataset cannot be registered.

The registry validates the declared classification. It does not inspect the contents of a dataset.

### `source`

- **Definition:** Where the dataset originated: the generator, tool or organisation it came from.
- **Format:** Non-empty string naming the origin, for example `Synthea`.
- **Validation:** Must not be missing.

`source` says where a dataset came from. How this particular dataset was created or obtained belongs in `provenance`.

### `provenance`

- **Definition:** Traceable information about how the dataset was created or obtained, sufficient for someone else to trace it back to its origin.
- **Format:** Non-empty string. For generated data, state the generator and its exact version so that the dataset can be regenerated.
- **Validation:** Mandatory. A registration with missing provenance is rejected. It is never accepted with a warning, and provenance is never treated as nullable.

### `permission`

- **Definition:** The licence, terms or restrictions that govern what may be done with the dataset, including reuse and redistribution.
- **Format:** Non-empty string naming the licence or terms and any restrictions.
- **Validation:** Must not be missing.

### `visibility`

- **Definition:** Who may access or view the dataset. It tells anyone storing, sharing or presenting the dataset who its intended audience is.
- **Format:** One of the proposed allowed values:
  - `PUBLIC`: anyone may access or view the dataset.
  - `INTERNAL`: only people inside the organisation may access or view the dataset.
- **Validation:** Must not be missing. Any other value is rejected.

The registry records visibility. It does not itself restrict access.

### Permission and visibility are independent

| | `permission` | `visibility` |
|---|---|---|
| Question answered | What may be done with the dataset? | Who may see the dataset? |
| Kind of value | Licence, terms or restrictions | `PUBLIC` or `INTERNAL` |

- `PUBLIC` visibility grants no right to reuse or redistribute a dataset. Those rights come only from `permission`.
- A permissive licence does not make an `INTERNAL` dataset public.

## Registration

Every entry is added through registration, which validates the whole entry before anything is stored.

A registration is rejected when:

1. any field is missing;
2. `classification` or `visibility` is not an allowed value;
3. the `dataset_id` already exists in the registry, even if every other field is identical.

When a registration is rejected:

- Registration raises an error. This follows the `CLAUDE.md` convention that exceptional errors are raised.
- The error states which field or rule failed.
- Nothing is stored and the registry is unchanged. An existing entry is never overwritten or altered.
- The rejection is never downgraded to a warning, and the registry never repairs an entry by guessing, defaulting or dropping a field.

This specification defines no operation to update or remove an entry.

## Storage

- Initial storage is in memory. Entries exist only for the lifetime of the process.
- YAML-based storage can be considered later, when Fixture 1 requires a committed registry entry. Entries loaded from a file must pass the same validation.

## Examples

Examples use YAML notation for readability only. Values are illustrative: a real entry records the actual generator version and terms.

### Valid registration

```yaml
dataset_id: ds_example_001
classification: SYNTHETIC
source: Synthea
provenance: "Generated with Synthea v3.2.0 on 2026-12-01 by Team B. 20 lab result rows."
permission: "Team-generated synthetic data. Use permitted for development and testing in this project. Redistribution not reviewed."
visibility: INTERNAL
```

### Invalid registrations

Each case starts from the valid example and changes one thing. Every case raises an error and stores nothing.

| Case | Change | Reason for rejection |
|---|---|---|
| Missing provenance | `provenance` omitted | `provenance` is missing |
| Blank provenance | `provenance: "   "` | `provenance` is missing |
| Duplicate ID | `ds_example_001` registered a second time | `dataset_id` already exists; the first entry is unchanged |
| Prohibited classification | `classification: DEIDENTIFIED` | Not an allowed value |
| Unknown visibility | `visibility: PRIVATE` | Not an allowed value |
| Missing permission | `permission: ""` | `permission` is missing |

## Open points

- `PUBLIC` and `INTERNAL` are proposed values and await confirmation, including what counts as inside the organisation.
- The Milestone 2 sprint notes describe the Fixture 1 entry as recording `synthetic` in lower case. This document uses `SYNTHETIC`. One spelling must be agreed, because values are matched exactly.
- Whether placeholder text such as `unknown` counts as missing provenance is not decided.
