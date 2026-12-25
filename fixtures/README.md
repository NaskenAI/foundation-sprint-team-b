# Fixtures

Fixed test files that the tests run against. All data here is synthetic. No
real or de-identified patient data may be added: see the data rules in
`CLAUDE.md`.

## Fixture 1

| File | What it is |
|---|---|
| `lab_001.csv` | The fixture: 20 lab result rows. This is the only input file. |
| `lab_001.registry.json` | Its dataset registry entry. Checked by `validate_dataset` in the tests. |
| `lab_001.provenance.csv` | Sidecar. One line per fixture row: where each part came from. |
| `lab_001.idmap.csv` | Sidecar. Which Synthea patient and encounter each `PATIENT_ID` and `ACC_NO` stands for. |
| `lab_001.expected.csv` | Golden set. The 20 expected facts and the outcome each must end in (Milestone 3). Not an input. |

The two sidecars and the golden set are **not** inputs. A fixture input is named `lab_NNN.csv`.
Anything that loads fixtures must open a fixture by that name and must not
read every `*.csv` in this folder.

### The 20 rows

| Rows | Content |
|---|---|
| 12 | Plain numeric, across three local codes |
| 2 | Comparators: `<0.01` and `>1000` |
| 2 | Value and unit in one field, with `RESULT_UNIT` empty |
| 2 | Absent with reason: `Not done`, `Sample rejected` |
| 1 | A local code that cannot be mapped: `ZZ9907` |
| 1 | Repeat measurement: same `ACC_NO` and `TEST_CODE` as an earlier row |

The fixture has six local codes. Five are meant to be mapped: `LAB0231`,
`LAB0412`, `LAB0518`, `LAB0655` and `LAB0788`. `ZZ9907` is the only one meant
to stay unresolved. Appearing once does not make a code unmappable: `LAB0655`
and `LAB0788` also appear once each.

Cells are kept exactly as authored. Do not trim, re-format or convert them.

`COLL_DATE` is date-only, written `DD/MM/YYYY`. That is on purpose: a date
like `02/10/2025` can be read two ways, and the ambiguous date is one of the
defects this fixture tests. Here it means 2 October 2025.

There is no repetition column. The repeat is the second row with the same
`ACC_NO` and `TEST_CODE`. How repetition numbers are assigned is a Milestone 3
decision.

### What came from Synthea and what did not

Synthea supplied the values and units of the plain numeric rows and of the
repeat row, and the day of every `COLL_DATE`. The day was rewritten as
`DD/MM/YYYY` and the time was dropped; the full Synthea timestamps are in
`lab_001.idmap.csv`. Patient numbers, accession numbers, local test codes and
names, reference ranges and the edge-case results were written by hand for
testing. `REF_RANGE` holds free-text test strings, not clinical claims. The
registry entry and `lab_001.provenance.csv` give the full detail.

### Regenerating the Synthea source

Raw Synthea output is not committed. To produce it again:

```
java -jar synthea-with-dependencies.jar -s 1001 -cs 1001 -r 20260101 -e 20260101 -p 10 --exporter.csv.export=true
```

- Synthea release `v4.0.0`, file `synthea-with-dependencies.jar`
- SHA-256 `ed43c20ad40ba5c3bc724503a5af032715fe3c491620b766148e7c2361e6ecc1`
- The file reports its version as `v3.4.0-18-ga07a65555` (build commit
  `a07a65555693beb64350c2fed7a8ded8901399c0`)
- Seed `1001`, clinician seed `1001`, reference and end date `2026-01-01`,
  10 patients, default state and configuration

Two runs of this command give the same rows, though Synthea may write them in
a different order.

### The golden set: `lab_001.expected.csv`

One row per expected fact: its key, the outcome it must end in, and the
evidence that outcome needs (decisions in `docs/reconcilable-unit.md`).
`make eval` compares a run with it and prints a table of each fact.

**It is a specification. Never change a row to make a test or `make eval`
pass.** Change it only when the team agrees the expected outcome was wrong.

`verified_by` is empty until someone checks the row by hand against
`lab_001.csv` and the decision document, then writes their initials. The
first version was drafted with AI assistance. Every row must be checked and
initialled before Milestone 3 is done. `make eval` reports how many are.
