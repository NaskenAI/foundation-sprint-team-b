"""Tests for the golden set file and the ``make eval`` report."""

import dataclasses
from pathlib import Path

import pytest

from foundation_sprint.evaluation import (
    EXPECTED_COLUMNS,
    LAB_001,
    GoldenSetError,
    evaluate,
    load_expected,
    main,
)
from foundation_sprint.ledger import PlacementStatus

HEADER = ",".join(EXPECTED_COLUMNS)


def write_golden(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "golden.csv"
    path.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")
    return path


# The golden set for fixture 1.


def test_golden_set_has_one_row_per_fixture_row() -> None:
    golden = load_expected(LAB_001.expected_path)
    assert [fact.row for fact in golden] == list(range(1, 21))


def test_golden_set_outcomes_per_decision_d9() -> None:
    by_row = {fact.row: fact for fact in load_expected(LAB_001.expected_path)}
    assert by_row[16].outcome is PlacementStatus.QUARANTINED
    assert by_row[16].reason_code == "UNMAPPED_CODE"
    for row in (19, 20):  # Sample rejected, Not done
        assert by_row[row].outcome is PlacementStatus.EMITTED
        assert by_row[row].fhir_path == "Observation.dataAbsentReason"
    emitted = [f for f in by_row.values() if f.outcome is PlacementStatus.EMITTED]
    assert len(emitted) == 19


# Golden set rules.


def test_emitted_needs_a_path(tmp_path: Path) -> None:
    path = write_golden(tmp_path, "1,S,A,C,1,EMITTED,Observation,,,,case,")
    with pytest.raises(GoldenSetError, match="fhir_path"):
        load_expected(path)


def test_quarantined_needs_a_reason_code(tmp_path: Path) -> None:
    path = write_golden(tmp_path, "1,S,A,C,1,QUARANTINED,,,,,case,")
    with pytest.raises(GoldenSetError, match="reason_code"):
        load_expected(path)


def test_reason_code_is_not_free_text(tmp_path: Path) -> None:
    path = write_golden(tmp_path, "1,S,A,C,1,LEDGER_ONLY,,,no home in R4,,case,")
    with pytest.raises(GoldenSetError, match="reason_code"):
        load_expected(path)


def test_excluded_needs_a_rule(tmp_path: Path) -> None:
    path = write_golden(tmp_path, "1,S,A,C,1,EXCLUDED,,,DUPLICATE,,case,")
    with pytest.raises(GoldenSetError, match="reason_rule"):
        load_expected(path)


def test_unknown_outcome_is_refused(tmp_path: Path) -> None:
    path = write_golden(tmp_path, "1,S,A,C,1,DROPPED,,,,,case,")
    with pytest.raises(GoldenSetError):
        load_expected(path)


def test_fact_listed_twice_is_refused(tmp_path: Path) -> None:
    row = "1,S,A,C,1,EMITTED,Observation,Observation.valueQuantity,,,case,"
    path = write_golden(tmp_path, row, row.replace("1,S", "2,S", 1))
    with pytest.raises(GoldenSetError, match="twice"):
        load_expected(path)


def test_wrong_columns_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "golden.csv"
    path.write_text("row,outcome\n1,EMITTED\n", encoding="utf-8")
    with pytest.raises(GoldenSetError, match="columns"):
        load_expected(path)


# The report.


def test_report_without_pipeline_output_states_denominators() -> None:
    text, passed = evaluate(LAB_001)
    assert passed
    assert "Facts in fixture:            20" in text
    assert "Facts in golden set:         20 of 20 facts" in text
    assert "0 of 20 facts (no pipeline output yet)" in text
    assert "not computed" in text
    assert "20 facts in = 19 EMITTED" in text


def test_report_shows_hand_verification_progress() -> None:
    text, _ = evaluate(LAB_001)
    assert "Golden rows hand-verified:" in text
    assert "of 20 golden rows" in text


def test_matching_outcomes_pass() -> None:
    golden = load_expected(LAB_001.expected_path)
    text, passed = evaluate(LAB_001, [(f.key, f.outcome) for f in golden])
    assert passed
    assert "Outcome matches:             20 of 20 facts" in text


def test_wrong_outcome_fails() -> None:
    golden = load_expected(LAB_001.expected_path)
    actual = [(f.key, f.outcome) for f in golden]
    actual[15] = (actual[15][0], PlacementStatus.LEDGER_ONLY)
    text, passed = evaluate(LAB_001, actual)
    assert not passed
    assert "MISMATCH" in text
    assert "Outcome matches:             19 of 20 facts" in text


def test_missing_outcome_fails_the_invariant() -> None:
    golden = load_expected(LAB_001.expected_path)
    text, passed = evaluate(LAB_001, [(f.key, f.outcome) for f in golden][:-1])
    assert not passed
    assert "NO OUTCOME" in text
    assert "Invariant, actual:           FAILS" in text


def test_golden_set_missing_a_fact_fails(tmp_path: Path) -> None:
    lines = LAB_001.expected_path.read_text(encoding="utf-8").splitlines()
    short = tmp_path / "short.csv"
    short.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    text, passed = evaluate(dataclasses.replace(LAB_001, expected_path=short))
    assert not passed
    assert "NOT IN GOLDEN SET" in text


def test_main_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "PASS" in capsys.readouterr().out
