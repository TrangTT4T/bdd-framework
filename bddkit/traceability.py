"""Traceability: requirement -> scenarios -> outcomes -> status, for one run.

Pure logic, unit-tested. The reporting plugin feeds it; bddkit.matrix merges several runs
(project x browser/device x platform) into one quality matrix in CI.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from bddkit.rules import Requirement, requirement_tags

# The worst outcome decides. A known defect is a requirement NOT met; flaky is not proof it is met.
STATUS_PRECEDENCE = (
    ("failed", "FAIL"),
    ("known-defect", "KNOWN DEFECT"),
    ("flaky", "FLAKY"),
    ("passed", "PASS"),
    ("manual", "MANUAL"),
    ("skipped", "SKIPPED"),
)
NOT_COVERED = "NOT COVERED"
NOT_RUN = "NOT RUN"


@dataclass(frozen=True)
class Result:
    nodeid: str
    scenario: str
    tags: frozenset[str]
    outcome: str  # passed failed flaky known-defect skipped manual
    message: str = ""


def status(outcomes: Iterable[str]) -> str:
    present = set(outcomes)
    for outcome, label in STATUS_PRECEDENCE:
        if outcome in present:
            return label
    return NOT_RUN


def build(registry: Mapping[str, Requirement], results: Iterable[Result]) -> dict[str, Any]:
    results = list(results)
    rows = []
    for req in registry.values():
        mine = [r for r in results if req.id in r.tags]
        rows.append(
            {
                "id": req.id,
                "title": req.title,
                "risk": req.risk,
                "scenarios": [{"name": r.scenario, "outcome": r.outcome} for r in mine],
                "status": status(r.outcome for r in mine) if mine else NOT_COVERED,
            }
        )
    untraced = [r for r in results if not requirement_tags(r.tags)]
    return {
        "requirements": rows,
        "untraced": [{"name": r.scenario, "outcome": r.outcome} for r in untraced],
        "counts": dict(Counter(r.outcome for r in results)),
    }


def to_markdown(title: str, matrix: Mapping[str, Any]) -> str:
    lines = [f"## Traceability - {title}", ""]
    counts = matrix["counts"]
    lines.append(" · ".join(f"**{k}** {v}" for k, v in sorted(counts.items())) or "no scenarios ran")
    lines += ["", "| Requirement | Risk | Scenarios | Status |", "|---|---|---|---|"]
    for row in matrix["requirements"]:
        names = "<br>".join(f"{s['name']} ({s['outcome']})" for s in row["scenarios"]) or "-"
        lines.append(f"| {row['id']} {row['title']} | {row['risk']} | {names} | **{row['status']}** |")
    if matrix["untraced"]:
        lines += ["", "Scenarios without a requirement:", ""]
        lines += [f"- {s['name']} ({s['outcome']})" for s in matrix["untraced"]]
    return "\n".join(lines) + "\n"
