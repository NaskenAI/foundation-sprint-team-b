"""Tests for the reconciliation invariant (plan, section 7.4).

The rule from the plan: if a test can be made to pass by adjusting a count
rather than by restoring the fact, the invariant is wrong. So several tests
here keep the counts balanced and still expect a failure.
"""

import pytest

from foundation_sprint.evaluation import LAB_001, load_expected, load_units
from foundation_sprint.ledger import PlacementStatus
from foundation_sprint.reconcilable import FactKey
from foundation_sprint.reconciliation import ReconciliationError, assert_invariant

EMITTED = PlacementStatus.EMITTED
QUARANTINED = PlacementStatus.QUARANTINED


def fixture_facts() -> list[FactKey]:
    return [fact.key for fact in load_units(LAB_001).facts]


def golden_outcomes() -> list[tuple[FactKey, PlacementStatus]]:
    return [(fact.key, fact.outcome) for fact in load_expected(LAB_001.expected_path)]


def test_golden_set_reconciles_with_fixture_1() -> None:
    report = assert_invariant(fixture_facts(), golden_outcomes())
    assert report.facts_in == 20
    assert sum(report.counts.values()) == 20
    assert "20 facts in = " in report.equation()


def test_dropped_row_fails_reconciliation() -> None:
    """Deliberately drop one fact. The invariant must catch it."""
    facts = fixture_facts()
    outcomes = golden_outcomes()[:-1]  # one fact's outcome removed
    with pytest.raises(ReconciliationError) as caught:
        assert_invariant(facts_in=facts, outcomes=outcomes)
    assert caught.value.missing == (facts[-1],)


def test_dropped_fact_cannot_be_hidden_by_balancing_the_count() -> None:
    """Drop one fact and invent another: counts balance, the check must not."""
    facts = fixture_facts()
    invented: FactKey = ("DEMO_LIS", "ACC-0000-000000", "LAB9999", 1)
    outcomes = golden_outcomes()[:-1] + [(invented, EMITTED)]
    assert len(outcomes) == len(facts)
    with pytest.raises(ReconciliationError) as caught:
        assert_invariant(facts, outcomes)
    assert caught.value.missing == (facts[-1],)
    assert caught.value.unexpected == (invented,)


def test_dropped_fact_cannot_be_hidden_by_counting_another_twice() -> None:
    facts = fixture_facts()
    outcomes = golden_outcomes()[:-1] + [(facts[0], QUARANTINED)]
    assert len(outcomes) == len(facts)
    with pytest.raises(ReconciliationError) as caught:
        assert_invariant(facts, outcomes)
    assert caught.value.missing == (facts[-1],)
    assert caught.value.duplicated == (facts[0],)


def test_repeat_measurement_cannot_stand_in_for_the_first() -> None:
    """Rows 2 and 4 share accession and code. Only repetition tells them apart."""
    facts = fixture_facts()
    first, repeat = facts[1], facts[3]
    assert first[:3] == repeat[:3]
    outcomes = [(key, status) for key, status in golden_outcomes() if key != first]
    with pytest.raises(ReconciliationError) as caught:
        assert_invariant(facts, outcomes)
    assert caught.value.missing == (first,)


def test_repeated_fact_in_is_a_programming_error() -> None:
    key: FactKey = ("S", "A", "C", 1)
    with pytest.raises(ValueError, match="repeats keys"):
        assert_invariant([key, key], [(key, EMITTED)])


def test_empty_run_reconciles() -> None:
    assert assert_invariant([], []).facts_in == 0


def test_counts_cover_every_status() -> None:
    keys: list[FactKey] = [("S", "A", "C", n) for n in range(1, 5)]
    outcomes = list(zip(keys, PlacementStatus, strict=True))
    report = assert_invariant(keys, outcomes)
    assert all(report.counts[status] == 1 for status in PlacementStatus)
