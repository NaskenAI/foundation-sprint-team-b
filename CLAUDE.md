# Nasken Interoperability Toolkit

Converts data from source systems into FHIR. The first case is a lab results CSV, which becomes a base FHIR R4 bundle with every source fact accounted for.

## Stack and commands

- Python 3.12
- Type check: `mypy src`
- Tests: `pytest`
- Start the development environment: `docker compose up -d --build --wait`

## Working rules

- Use one branch per task.
- Never push directly to `main`.
- Do not add new dependencies without asking first.
- Never change expected test values without asking first.
- Never commit `.env` or secrets.

## Pipeline

Parser → Mapping → Canonical facts → Projection → Validator → Reconciliation

## Boundaries — do not work around these

- Source adapters contain no FHIR logic and no knowledge of any target.
- No mapping rule names a target profile. Profiling happens in projection.
  - Do not put a target profile identifier anywhere under the mapping or source-adapter paths.
- Projection may not re-map source values or reach back into source records.
  - If projection needs something the canonical layer lacks, log a mapping gap against the source mapping set. Never patch it in projection.
- Resource identity derives from natural keys in one place. No component invents an id.
  - If a natural key is absent or non-unique, quarantine. Never fall back to a row number, a hash of the whole row, or a generated sequence.
  - Exception: when the source has no repetition field, repetition is assigned in file order, starting at 1, among rows from the same patient that share accession and local code but differ in at least one other cell (genuine repeats). It is part of the natural key, not a fallback (`docs/reconcilable-unit.md`, D3). Exact duplicate rows are never numbered: quarantine every copy as `DUPLICATE_ROW`. An accession naming more than one patient is quarantined as `ACCESSION_PATIENT_CONFLICT` (D8).
  - Known limitation: repetition is numbered within one file and by file order. A reordered or corrected resend can give a repeat a different id, and the same accession and local code in two files get the same id, so a different result in a later file replaces the earlier one (D4), pending the founder's decision.
- Field mapping and terminology mapping are separate objects with separate approval.
- AI emits candidates only. It never writes to approved tables or to output.

## Data rules

- No real patient data. Not de-identified. Not for testing.
  - A dataset without recorded provenance must not be registrable: the registration function raises. Do not make it a warning or a nullable column.
- An unknown value is never zero. `Not done` is never an empty string.
  - `Not done` must produce `dataAbsentReason` with no `value[x]`.
- Never convert between units. Code them, do not convert them.
  - Example: glucose in `mg/dL` on some rows and `mmol/L` on others under one local code. Preserve both exactly as authored and raise a review item. Never harmonise them.
- Every source fact ends in exactly one of: EMITTED, QUARANTINED, EXCLUDED, LEDGER_ONLY.
  - Never discard a source field silently: an unmapped field becomes `LEDGER_ONLY`, not an omission. Give every non-`EMITTED` fact a machine-readable reason code, not free text.

## Conventions

- Errors that are data are returned. Errors that are exceptional are raised.
  - Quarantine a malformed row with its exact coordinates (file, row, column) and let the run continue.
- Every normalisation names its rule and version.
  - Write the rule as `name@version`: `trim+parse_decimal@v3`, not `parse_decimal`.
- Raw and normalised values are both retained, always, in the same record.
  - Keep the raw value exactly as it appeared, whitespace included. Never discard it once parsing succeeds.
