"""The reconciliation invariant (plan, section 7.4).

::

    count(result_facts_in) == count(EMITTED) + count(QUARANTINED)
                            + count(EXCLUDED) + count(LEDGER_ONLY)

The check compares facts, not only counts. Every fact that went in must have
exactly one outcome, and every outcome must belong to a fact that went in.
Counts alone could balance with one fact dropped and another invented; this
check cannot be made to pass by adjusting a number, only by restoring the
fact.

A violation is a release-blocking defect, so it raises.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from foundation_sprint.ledger import PlacementStatus
from foundation_sprint.reconcilable import FactKey


class ReconciliationError(Exception):
    """Facts in and outcomes out do not reconcile.

    ``missing`` went in and have no outcome. ``unexpected`` have an outcome
    but did not go in. ``duplicated`` have more than one outcome.
    """

    def __init__(
        self,
        missing: Sequence[FactKey],
        unexpected: Sequence[FactKey],
        duplicated: Sequence[FactKey],
    ) -> None:
        self.missing = tuple(missing)
        self.unexpected = tuple(unexpected)
        self.duplicated = tuple(duplicated)
        parts = []
        if self.missing:
            parts.append(f"{len(self.missing)} fact(s) with no outcome: {list(self.missing)}")
        if self.unexpected:
            parts.append(
                f"{len(self.unexpected)} outcome(s) for facts that did not go in: "
                f"{list(self.unexpected)}"
            )
        if self.duplicated:
            parts.append(
                f"{len(self.duplicated)} fact(s) with more than one outcome: "
                f"{list(self.duplicated)}"
            )
        super().__init__("Reconciliation failed. " + "; ".join(parts))


@dataclass(frozen=True, slots=True)
class ReconciliationReport:
    """The invariant, after it held."""

    facts_in: int
    counts: Mapping[PlacementStatus, int]

    def equation(self) -> str:
        """The invariant written out with this run's numbers."""
        terms = " + ".join(
            f"{self.counts.get(status, 0)} {status.value}" for status in PlacementStatus
        )
        return f"{self.facts_in} facts in = {terms}"


def assert_invariant(
    facts_in: Iterable[FactKey],
    outcomes: Iterable[tuple[FactKey, PlacementStatus]],
) -> ReconciliationReport:
    """Check that every fact in has exactly one outcome. Raise if not.

    ``facts_in`` must not repeat a key: a repeated key means the reconcilable
    unit is wrong, which raises ``ValueError``.
    """
    fact_list = list(facts_in)
    repeated_in = [key for key, n in Counter(fact_list).items() if n > 1]
    if repeated_in:
        raise ValueError(f"facts_in repeats keys: {repeated_in}")
    expected = set(fact_list)

    outcome_list = list(outcomes)
    per_fact = Counter(key for key, _ in outcome_list)
    missing = [key for key in fact_list if key not in per_fact]
    unexpected = [key for key in per_fact if key not in expected]
    duplicated = [key for key, n in per_fact.items() if n > 1 and key in expected]
    if missing or unexpected or duplicated:
        raise ReconciliationError(missing, unexpected, duplicated)

    counts = Counter(status for _, status in outcome_list)
    report = ReconciliationReport(len(fact_list), dict(counts))
    # Follows from the checks above. Kept so the equation itself is asserted.
    if report.facts_in != sum(counts.values()):
        raise ReconciliationError(missing, unexpected, duplicated)
    return report
