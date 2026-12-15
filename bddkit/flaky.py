"""Flaky tests: failed, run again in a fresh browser/app session, then passed.

pytest-rerunfailures (``--reruns 1``) runs a failed test once more with new fixtures. A pass on
the rerun is recorded as **flaky** - never as a plain pass - with the first failure kept as
evidence. Failing twice is a plain, reproducible failure. Pure logic, unit-tested.
"""

from __future__ import annotations

from dataclasses import dataclass, field

FLAKY = "flaky"
RERUN = "rerun"


@dataclass
class FlakyTracker:
    first_failures: dict[str, str] = field(default_factory=dict)
    flaky: dict[str, str] = field(default_factory=dict)

    def failed_once(self, nodeid: str, failure: str) -> None:
        self.first_failures.setdefault(nodeid, first_line(failure))

    def final_outcome(self, nodeid: str, outcome: str) -> str:
        if outcome == "passed" and nodeid in self.first_failures:
            self.flaky[nodeid] = self.first_failures[nodeid]
            return FLAKY
        return outcome


def first_line(failure: str) -> str:
    """The line that says what went wrong: the first ``E   ...`` line, else the last line."""
    lines = [line.strip() for line in failure.splitlines() if line.strip()]
    errors = [line.removeprefix("E").strip() for line in lines if line.startswith("E ")]
    text = errors[0] if errors else (lines or ["(no message)"])[-1]
    return text[:300]
