# The reconcilable unit

**Status: Agreed, 30 December 2026.** D1 to D3 and D5 to D9 are agreed by all four engineers. D4 is agreed by the team and waits for the founder's answer on decision 3 (deterministic identity). Milestone 4 does not start until that answer is recorded here.

This document defines what one countable source fact is for lab data. It is the left-hand side of the reconciliation invariant (plan, section 7.4):

```
count(result_facts_in) == count(EMITTED)
                        + count(QUARANTINED)
                        + count(EXCLUDED)
                        + count(LEDGER_ONLY)
```

If this definition is ambiguous, that equation cannot be computed, and every metric built on it is unreliable.

Milestone 4 (identity), the fixture 1 golden set and every Milestone 6 implementation depend on this document. Do not change an `Agreed` decision without all four engineers agreeing again.

## Summary

| # | Question | Decision | Status |
|---|---|---|---|
| D1 | What is a fact | `(source_system_id, accession, local_test_code, repetition)` | Agreed |
| D2 | How many facts a row produces | At least one. Fixture 1 produces 20 | Agreed |
| D3 | How repetition is assigned | File order within the key group, starting at 1, for genuine repeats only (Option B) | Agreed |
| D4 | Dependence on row order | Option (a): accepted and recorded as a known limitation. Raised with the founder before Milestone 4 | Agreed by the team. Awaiting the founder |
| D5 | Function signature | Takes the whole file, returns facts and key quarantines. `source_system_id` is part of the reconcilable key | Agreed |
| D6 | Raw or normalised key values | Normalised by `trim@v1`, rule recorded | Agreed |
| D7 | Missing key part | Quarantined with a reason code. No fact identity is invented | Agreed |
| D8 | Identical duplicate rows | Every copy quarantined as `DUPLICATE_ROW`. An accession naming more than one patient quarantines every row of it as `ACCESSION_PATIENT_CONFLICT` (Option B) | Agreed |
| D9 | Outcome boundaries for fixture 1 edge cases | See D9 | Agreed |

### How agreement was reached

| Engineer | Position |
|---|---|
| Medhini | Agrees with D3 and D8 (Option B), D5 (`source_system_id` in the key, `trim@v1`, no artificial key for a missing part), and D4 option (a). Agrees with D1, D2, D6, D7 and D9 if the definitions and tests are consistent |
| Likhitha, Siddartha | Agree with the approach. Ask that the invariant fix and regression tests are prepared apart from the shared branch, that D3/D8 is checked against CLAUDE.md, and that the D5 to D7 ledger changes are discussed together before integration |
| Manya | Proposed Option B and D4 option (a) |
| All four | Agreed D1 to D9 as revised here, including Likhitha's blank patient rule and Medhini's corrected-resend note under D4 |

Do not change an `Agreed` decision without all four engineers agreeing again.

## D1. What a fact is

A result fact is the tuple:

```
(source_system_id, accession, local_test_code, repetition)
```

| Part | Fixture 1 column | Notes |
|---|---|---|
| `source_system_id` | none: from `SourceRecord.source_system_id` | The system that produced the file, not the file name |
| `accession` | `ACC_NO` | |
| `local_test_code` | `TEST_CODE` | The local code, before any mapping |
| `repetition` | none: derived, see D3 | |

The other columns (`PATIENT_ID`, `TEST_NAME`, `RESULT_VAL`, `RESULT_UNIT`, `REF_RANGE`, `COLL_DATE`) describe a fact. They are not facts and are not counted. Each one still ends up in the ledger with a placement status.

**Count facts, not rows.** A row that becomes several Observations counts as several facts.

## D2. Facts per row

Every row produces at least one fact. A row with no usable result still produces a fact, which then gets an outcome. Nothing disappears between reading and counting.

- `Not done`, `Sample rejected` and the unmappable code `ZZ9907` are each one fact.
- A value and unit in one field (`95.7 mg/dL`) is one fact. The field is split while parsing, and the fact count does not change.
- Fixture 1 has no panel rows, so it produces exactly **20 facts**.

## D3. Repetition

Fixture 1 has no repetition column. Repetition is derived.

**Decision (Option B):**

- First remove from numbering every record that is quarantined (D7, D8). Those get no identity and use up no number.
- Group the remaining records by `(source_system_id, accession, local_test_code)`.
- Within each group, number the records in file order (`SourceRecord.row`), **starting at 1**.
- What is left in a group of two or more is a set of **genuine repeats**: rows that differ in at least one cell. Exact copies never reach numbering (D8).
- Most facts have repetition 1.

The plan's fixture table already calls the repeat "repetition 2", so numbering starts at 1.

In fixture 1, data rows 2 and 4 (`ACC-2025-114872`, `LAB0412`, values `3.4` and `1.6`) get repetitions 1 and 2.

**Alternatives considered:**

- *Order by collection time.* Rejected: `COLL_DATE` is date-only, and both repeat rows are `28/09/2025`.
- *Start at 0.* Rejected: it contradicts the plan's wording, and "repetition 1 of 1" reads more naturally in reports.

**Checked against CLAUDE.md.** The rule is: *"If a natural key is absent or non-unique, quarantine. Never fall back to a row number, a hash of the whole row, or a generated sequence."*

- For genuine repeats, repetition is a natural part of the key (plan, sections 7.3 and 7.4). The rows really are different results, and the source gives their order. This is not an invented id.
- For exact copies, the rows cannot be told apart. Numbering them 1 and 2 would be a generated sequence covering up a non-unique key, which breaks the rule. The earlier draft of D8 (two facts) did exactly that. Option B quarantines them instead, as the plan's `test_duplicate_natural_key_quarantines` requires.

## D4. Dependence on row order

Under D3, if the same results arrive in a different order, the repeats are numbered differently. The fixture README notes that Synthea may write rows in a different order on two runs. Milestone 4 derives UUIDv5 ids from this key, so a change of order changes ids.

**Decision (option a, awaiting the founder):**

- Accept this for the source formats we know.
- A reordered file counts as a different extraction, not the same file. It may give genuine repeats different identities.
- Record it as a known limitation, and raise it with the founder as part of decision 3 (deterministic identity) before Milestone 4 starts. Milestone 4 does not start until this is written down and the founder has answered.

**Which facts are affected:** any fact that shares its `(source_system_id, accession, local_test_code)` group with another row, in the same file or in another file. That includes repetition 1: in the second effect below, the result at repetition 1 changes. A fact alone in its group, in every file it appears in, is not affected. In fixture 1 the only such group is rows 2 and 4. Exact copies are never numbered: D8 quarantines them in any order.

**Known limitation (to record before Milestone 4):** the identity of a genuine repeat depends on file order. If a source re-sends the same results in a different order, repeats in the same `(source_system_id, accession, local_test_code)` group may swap identities.

**Second effect: a corrected resend can move an identity to a different result** (raised by Medhini). Quarantined copies use up no number (D8, open point 3). So when the source fixes the data and resends, the numbering changes:

| Send | Rows in the group | Outcome |
|---|---|---|
| First | `3.4`, `3.4`, `1.6` | Both `3.4` rows are `DUPLICATE_ROW`. `1.6` is repetition 1 |
| Corrected resend | `3.4`, `1.6` | `3.4` is repetition 1. `1.6` is repetition 2 |

In Milestone 4 the id that `1.6` had (repetition 1) now belongs to `3.4`, and `1.6` gets a new id. Re-processing would update the Observation that held `1.6` so that it holds `3.4`.

- No other numbering rule removes this. If quarantined copies did use up numbers, `1.6` would be repetition 3 in the first send and 2 in the resend, so its id would still change. Any numbering based on order shifts when rows are added or removed earlier in the group.
- It affects only groups with more than one row. Nothing is lost or double-counted, and the invariant still holds.
- Included in the founder question, with D4. Possible later mitigations, none proposed yet: a source result sequence number where one exists, or a review item when a group's repetitions change between extractions.

**Third effect: the same key in two files** (raised by Medhini). `reconcilable_units` takes one file at a time and numbers repetition within that file. So the same accession and test code in two files from the same source system both get repetition 1, and the same key:

| File | Row for `ACC-1` + `LAB0412` | Key |
|---|---|---|
| First delivery | `3.4` | `(S, ACC-1, LAB0412, 1)` |
| Later delivery | `1.6` | `(S, ACC-1, LAB0412, 1)` |

- If the later file resends the same result, the same key is what we want: re-processing is idempotent and creates no duplicate.
- If the later file carries a different result for that accession and test (a repeat run delivered later, or a corrected value), it gets the same key, so in Milestone 4 the same id. It replaces the first result, which is then no longer emitted under its own id.
- The key alone cannot tell these two cases apart. Each file's reconciliation still balances, because the invariant runs per file. Across files, the ledger holds two entries with the same key.
- Included in the founder question, with D4. No mitigation is proposed yet. One option for later: carry the extraction or file identity in the ledger, so a key seen again with a different value raises a review item.

## D5. Function signature

`reconcilable_unit(record) -> ResultFact` cannot assign repetition, because repetition depends on other rows. It also cannot return several facts for one row.

**Decision:**

As implemented in `src/foundation_sprint/reconcilable.py`:

```python
@dataclass(frozen=True, slots=True)
class ResultFact:
    unit: ReconcilableUnit          # from ledger.py: source_system_id, accession,
                                    # local_code, repetition
    record: SourceCoordinates       # where it came from: file and row, column = TEST_CODE
    key_rule: str                   # normalisation rule applied to key parts: "trim@v1"

    source_system_id: str           # property: unit.source_system_id
    key: FactKey                    # property: (source_system_id, accession, local_code, repetition)


@dataclass(frozen=True, slots=True)
class KeyColumns:
    accession: str                  # ACC_NO in fixture 1
    local_test_code: str            # TEST_CODE
    patient: str                    # PATIENT_ID. Not part of the key: read only for D8


@dataclass(frozen=True, slots=True)
class KeyQuarantine:
    source_system_id: str
    reason: KeyQuarantineReason     # MISSING_ACCESSION, MISSING_TEST_CODE, MISSING_PATIENT_ID,
                                    # ACCESSION_PATIENT_CONFLICT, DUPLICATE_ROW
    coordinates: SourceCoordinates  # the exact cell that caused it
    related_rows: tuple[int, ...]   # the other rows in the same conflict or duplicate set


@dataclass(frozen=True, slots=True)
class ReconcilableUnits:
    facts: tuple[ResultFact, ...]
    quarantined: tuple[KeyQuarantine, ...]


def reconcilable_units(
    records: Sequence[SourceRecord], key_columns: KeyColumns
) -> ReconcilableUnits:
    ...
```

`KeyColumns` names the accession, test code and patient columns, because those names belong to one source schema (`ACC_NO`, `TEST_CODE` and `PATIENT_ID` in fixture 1). The patient column is not part of the key: it is read only for `MISSING_PATIENT_ID` and `ACCESSION_PATIENT_CONFLICT`.

- Records must come from one file, with row numbers increasing. Anything else raises `ValueError`: a reordered file is read again, not sorted here (D4).
- `ResultFact.unit` reuses `ReconcilableUnit` from the Source Fact Ledger (Milestone 2), so there is one definition of the unit, not two.

**Ledger changes (agreed, reviewed by Medhini and Siddartha).** The Milestone 2 ledger had no `source_system_id` in `ReconcilableUnit`, and kept blank key parts in a unit. Both now follow this document:

- `ReconcilableUnit` has four parts: `source_system_id`, `accession`, `local_code`, `repetition`. Every text part must be non-blank and already `trim@v1`, otherwise it raises (a programming error).
- `LedgerEntry` gets `source_system_id`, and `reconcilable_unit` may be `None`. `None` is allowed only for `QUARANTINED`. The entry still keeps its system, its exact coordinates (`value.coordinates`), its raw value and its reason code (Likhitha's point on D5 to D7). If a unit is present, its system must match the entry's.
- `fact_id` is required when the entry has a unit, and must be `None` when it has none (Siddartha's review). D7 creates no identity for a keyless fact, so the ledger does not give it a made-up id either. It is identified by `source_system_id` plus file, row and column. "No unit" covers every fact with no valid key: a missing key part, a missing patient, a patient conflict or a duplicate row.
- `ResultFact.source_system_id` now comes from the unit, so it is stored once.

- `record` is evidence of where the fact came from. It is **not** part of the fact's identity.
- A missing key part is a data error, so it is returned, not raised (project convention).
- `len(facts) + len(quarantined)` is the number of facts that went in. Every quarantined key counts as one fact with the outcome `QUARANTINED`.
- **The invariant includes them.** `assert_invariant(facts_in, outcomes, key_quarantined)` takes the key quarantines' source coordinates and counts each one as one fact in and one `QUARANTINED` outcome. One row cannot be passed twice. Before this fix, the invariant on actual outcomes saw only facts with a key, so a file with quarantined rows reported a smaller "facts in" than it had.
- Names are agreed as written.

## D6. Raw or normalised key values

**Decision:** build the key from values normalised by `trim@v1` (leading and trailing whitespace removed), with no change of case. Record the rule in `ResultFact.key_rule`.

- `" LAB0231"` and `LAB0231` are then the same code.
- `lab0231` and `LAB0231` stay different. Case is not changed, because some systems treat it as meaningful.
- The raw value is kept unchanged in the `SourceValue`, as always.
- Because identity depends on the key, changing `key_rule` changes identity. Any change to it needs all four engineers to agree, and a new version number.

## D7. Missing key part

A key part is **missing** if it is empty or contains only whitespace after `trim@v1`.

**Decision:**

- The row is still counted. It produces one `KeyQuarantine`, with reason `MISSING_ACCESSION` or `MISSING_TEST_CODE` and the exact cell's coordinates.
- No fact identity is created for it. Do not substitute the row number, a hash of the row or a generated sequence (project rule).
- Two rows with blank accessions never share a key, because neither gets one.
- `source_system_id` cannot be missing, because `SourceRecord` already rejects it.

Fixture 1 has no missing key parts. The test builds its own records for this case.

## D8. Identical duplicate rows, and accessions shared by patients

**Decision (Option B):**

- **Exact duplicate rows.** Two or more rows from the same `source_system_id` whose cells are all equal after `trim@v1`. **Every copy** is quarantined as `DUPLICATE_ROW`, with the test code cell's coordinates and the other copies' rows. None becomes a fact, because nothing tells the copies apart (see D3). Each copy is still counted as one fact.
- **Accession naming more than one patient.** If the rows that share an accession name two or more different patients (compared after `trim@v1`), **every row** of that accession is quarantined as `ACCESSION_PATIENT_CONFLICT`, with the patient cell's coordinates and the accession's other rows. The check covers every row that carries the accession, including rows whose test code is missing.
- **One row, one outcome.** Precedence, first match wins: `MISSING_ACCESSION`, `MISSING_TEST_CODE`, `MISSING_PATIENT_ID`, `ACCESSION_PATIENT_CONFLICT`, `DUPLICATE_ROW`, fact.
- Nothing is removed silently. A quarantined row is visible, has a reason and is counted.

*Replaces the earlier draft (two identical rows are two facts, repetitions 1 and 2), which broke the CLAUDE.md identity rule.*

**Settled details:**

1. A blank patient (empty or whitespace after `trim@v1`) is quarantined as `MISSING_PATIENT_ID` (Likhitha's proposal): the Patient natural key is absent, so CLAUDE.md requires quarantine. It names nobody, so it never causes `ACCESSION_PATIENT_CONFLICT` for the accession's other rows.
2. Rows that differ only in surrounding whitespace are duplicates, because cells are compared after `trim@v1`, the same rule as the key.
3. Quarantined copies use up no repetition number. With rows `3.4`, `3.4`, `1.6`, the two `3.4` copies are quarantined and `1.6` gets repetition 1.

## D9. Outcome boundaries for the fixture 1 edge cases

This is not the golden set. The golden set is written separately, by hand, before any code. This section only agrees which outcome each kind of case belongs to, because that affects the counts.

| Case | Fixture 1 | Outcome | Reason |
|---|---|---|---|
| Absent with reason | `Not done`, `Sample rejected` | `EMITTED` | An Observation with `dataAbsentReason` and no `value[x]` (project rule). The test was ordered; only the result is absent |
| Code that cannot be mapped | `ZZ9907` | `QUARANTINED`, reason `UNMAPPED_CODE` | It needs someone to act. `LEDGER_ONLY` is for data that has no place in the target, not data that could not be mapped |
| Comparator | `<0.01`, `>1000` | `EMITTED` | Comparator kept |
| Value and unit in one field | `95.7 mg/dL`, `1.2 mg/dL` | `EMITTED` | Split while parsing, still one fact |
| Missing key part | none | `QUARANTINED`, reason per D7 | |
| Blank patient | none | `QUARANTINED`, reason `MISSING_PATIENT_ID` | D8 |
| Exact duplicate row | none | `QUARANTINED`, reason `DUPLICATE_ROW`, every copy | D8 |
| Accession naming two patients | none | `QUARANTINED`, reason `ACCESSION_PATIENT_CONFLICT`, every row of the accession | D8 |

## Fixture 1: the 20 facts

`S` stands for fixture 1's `source_system_id`. Row numbers count data rows from 1, not counting the header (as `SourceCoordinates` does).

| Row | accession | local_test_code | repetition |
|---|---|---|---|
| 1 | ACC-2025-114872 | LAB0231 | 1 |
| 2 | ACC-2025-114872 | LAB0412 | 1 |
| 3 | ACC-2025-114872 | LAB0518 | 1 |
| 4 | ACC-2025-114872 | LAB0412 | **2** |
| 5 | ACC-2025-114873 | LAB0231 | 1 |
| 6 | ACC-2025-114873 | LAB0412 | 1 |
| 7 | ACC-2025-114873 | LAB0518 | 1 |
| 8 | ACC-2025-114873 | LAB0788 | 1 |
| 9 | ACC-2025-114874 | LAB0231 | 1 |
| 10 | ACC-2025-114874 | LAB0412 | 1 |
| 11 | ACC-2025-114874 | LAB0518 | 1 |
| 12 | ACC-2025-114874 | LAB0655 | 1 |
| 13 | ACC-2025-114875 | LAB0231 | 1 |
| 14 | ACC-2025-114875 | LAB0412 | 1 |
| 15 | ACC-2025-114875 | LAB0518 | 1 |
| 16 | ACC-2025-114875 | ZZ9907 | 1 |
| 17 | ACC-2024-114876 | LAB0231 | 1 |
| 18 | ACC-2024-114876 | LAB0412 | 1 |
| 19 | ACC-2024-114876 | LAB0518 | 1 |
| 20 | ACC-2025-114877 | LAB0231 | 1 |

20 facts, no key quarantines. Rows 2 and 4 differ (`3.4` and `1.6`), so they are genuine repeats, not duplicates. No accession names two patients. Option B leaves this table and the golden set unchanged.

## The test

One test module, agreed by all four engineers. It must check:

1. Fixture 1 gives 20 facts and no key quarantines, matching the table above.
2. Rows 2 and 4 get repetitions 1 and 2. Every other fact gets repetition 1.
3. Running it twice on the same records gives identical output.
4. A blank accession gives one `KeyQuarantine` with `MISSING_ACCESSION` and the cell's coordinates, and no fact.
5. Two rows with blank accessions and the same code give two quarantines, not one fact with repetition 2.
6. Whitespace around a key value does not change the key (`trim@v1`), and case does.
7. Two identical rows give two `DUPLICATE_ROW` quarantines and no fact. Genuine repeats get repetitions 1 and 2. An accession naming two patients quarantines every row of it as `ACCESSION_PATIENT_CONFLICT`. Precedence follows D8.
8. Every fact points back to its source row.
9. `len(facts) + len(quarantined)` equals the number of facts that went in, and every input row appears exactly once.
10. The invariant counts key quarantines on both sides, and they cannot stand in for a dropped keyed fact (`tests/test_reconciliation.py`). The `make eval` report does the same for a file with a blank accession row: 3 rows give "3 facts in", for the golden set and for actual outcomes (`tests/test_evaluation.py`).

## Not decided here

Write these down if they come up, and move on. None of them changes what a fact is.

| Topic | Where it belongs |
|---|---|
| Ambiguous `DD/MM/YYYY` dates (`02/10/2025`) | Parsing, Milestone 6 |
| Free-text reference ranges (`Normal`, `<150`, blank) | Parsing, Milestone 6 |
| Units, including a unit inside the value field | Parsing, Milestone 6. Never converted |
| Panel rows that become several facts | When a fixture contains one. The signature (D5) already allows it |
| Exact UUIDv5 derivation | Milestone 4 |

## Sign-off

Recorded by Manya on 30 December 2026. Each engineer confirms by approving PR #7.

| Engineer | Agreed |
|---|---|
| Manya | D1 to D9, 30 Dec 2026 |
| Medhini | D1 to D9, 30 Dec 2026 |
| Likhitha | D1 to D9, 30 Dec 2026 |
| Siddartha | D1 to D9, 30 Dec 2026 |

D4 also needs the founder's answer. Record it here, with its date, before Milestone 4.
