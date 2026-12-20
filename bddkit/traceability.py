"""Traceability: requirement -> scenarios -> outcomes -> status, for one run.

Pure logic, unit-tested. The reporting plugin feeds it; bddkit.matrix merges several runs
(project x browser/device x platform) into one quality matrix in CI.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from html import escape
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
    feature: str = ""
    step: str = ""  # the Gherkin step that failed
    evidence: str = ""  # folder under reports/ with screenshot, page source, JSON
    duration: float = 0.0  # seconds

    def as_dict(self) -> dict[str, Any]:
        return {
            "nodeid": self.nodeid,
            "feature": self.feature,
            "name": self.scenario,
            "tags": sorted(self.tags),
            "outcome": self.outcome,
            "message": self.message,
            "step": self.step,
            "evidence": self.evidence,
            "duration": round(self.duration, 2),
        }


# Outcomes worth a closer look: the "Problems" section of every report, and the issue sync.
PROBLEM_OUTCOMES = ("failed", "flaky")
# Outcomes whose failed step and evidence are kept: a known defect fails at a step too.
STEP_OUTCOMES = (*PROBLEM_OUTCOMES, "known-defect")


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
        "results": [r.as_dict() for r in results],
        "duration": round(sum(r.duration for r in results), 2),
    }


def pass_rate(counts: Mapping[str, int]) -> float | None:
    """Passed / executed, in percent. Flaky and known defects count as executed, not passed."""
    executed = sum(v for k, v in counts.items() if k not in {"skipped", "manual"})
    return round(100 * counts.get("passed", 0) / executed, 1) if executed else None


def problems(matrix: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [r for r in matrix.get("results", []) if r["outcome"] in PROBLEM_OUTCOMES]


def summary_line(matrix: Mapping[str, Any]) -> str:
    rate = pass_rate(matrix["counts"])
    parts = [counts_line(matrix["counts"])]
    if rate is not None:
        parts.append(f"pass rate **{rate}%**")
    if matrix.get("duration"):
        parts.append(f"{matrix['duration']}s")
    return " · ".join(parts)


def _one_line(text: str, limit: int = 160) -> str:
    line = " ".join(text.split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|")


# Colour per status and per outcome. GitHub's Job Summary strips CSS, so markdown uses coloured
# symbols (they render everywhere); the HTML report uses real colours.
STATUS_ICON = {
    "PASS": "🟢",
    "FAIL": "🔴",
    "FLAKY": "🟡",
    "KNOWN DEFECT": "🟠",
    "MANUAL": "⚪",
    "SKIPPED": "⚪",
    NOT_COVERED: "🟣",
    NOT_RUN: "⚫",
}
OUTCOME_ICON = {
    "passed": "🟢",
    "failed": "🔴",
    "flaky": "🟡",
    "known-defect": "🟠",
    "manual": "⚪",
    "skipped": "⚪",
}
STATUS_COLOUR = {  # background, text
    "PASS": ("#dafbe1", "#116329"),
    "FAIL": ("#ffebe9", "#a40e26"),
    "FLAKY": ("#fff8c5", "#7d4e00"),
    "KNOWN DEFECT": ("#fff1e5", "#953800"),
    "MANUAL": ("#f6f8fa", "#57606a"),
    "SKIPPED": ("#f6f8fa", "#57606a"),
    NOT_COVERED: ("#fbefff", "#6e40c9"),
    NOT_RUN: ("#eaeef2", "#24292f"),
}
OUTCOME_STATUS = {
    "passed": "PASS",
    "failed": "FAIL",
    "flaky": "FLAKY",
    "known-defect": "KNOWN DEFECT",
    "manual": "MANUAL",
    "skipped": "SKIPPED",
}


def badge(status: str) -> str:
    """``🟢 **PASS**`` for markdown tables."""
    return f"{STATUS_ICON.get(status, '')} **{status}**".strip() if status else ""


def outcome_text(outcome: str) -> str:
    return f"{OUTCOME_ICON.get(outcome, '')} {outcome}".strip()


def counts_line(counts: Mapping[str, int]) -> str:
    return " · ".join(f"{OUTCOME_ICON.get(k, '')} **{k}** {v}" for k, v in sorted(counts.items())) or "no scenarios ran"


def to_markdown(title: str, matrix: Mapping[str, Any]) -> str:
    lines = [f"## Traceability - {title}", ""]
    lines.append(summary_line(matrix))
    lines += ["", "| Requirement | Risk | Scenarios | Status |", "|---|---|---|---|"]
    for row in matrix["requirements"]:
        names = "<br>".join(f"{outcome_text(s['outcome'])} {s['name']}" for s in row["scenarios"]) or "-"
        lines.append(f"| {row['id']} {row['title']} | {row['risk']} | {names} | {badge(row['status'])} |")
    if matrix["untraced"]:
        lines += ["", "Scenarios without a requirement:", ""]
        lines += [f"- {outcome_text(s['outcome'])} {s['name']}" for s in matrix["untraced"]]
    found = problems(matrix)
    if found:
        lines += ["", "### Problems", "", "| Scenario | Failed step | Error | Evidence |", "|---|---|---|---|"]
        for r in found:
            lines.append(
                f"| {outcome_text(r['outcome'])} {_md_cell(r['name'])} | {_md_cell(r['step']) or '-'} "
                f"| {_md_cell(_one_line(r['message'])) or '-'} | {r['evidence'] or '-'} |"
            )
    lines += ["", "🟢 pass · 🔴 fail · 🟡 flaky · 🟠 known defect · ⚪ skipped/manual · 🟣 not covered"]
    return "\n".join(lines) + "\n"


HTML_STYLE = """
body { font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 24px; color: #1f2328; }
h1 { font-size: 22px; } table { border-collapse: collapse; width: 100%; margin: 16px 0; }
th, td { border: 1px solid #d0d7de; padding: 8px 10px; text-align: left; vertical-align: top; }
th { background: #f6f8fa; } .status { font-weight: 600; white-space: nowrap; text-align: center; }
.pill { display: inline-block; border-radius: 12px; padding: 2px 10px; margin: 2px 4px 2px 0; font-weight: 600; }
.scenario { display: block; margin: 2px 0; }
.error { font-family: ui-monospace, monospace; font-size: 12px; white-space: pre-wrap; }
"""


def colour_cell(status: str, text: str | None = None) -> str:
    background, colour = STATUS_COLOUR.get(status, ("#ffffff", "#1f2328"))
    return f'<td class="status" style="background:{background};color:{colour}">{escape(text or status)}</td>'


def pill(status: str, text: str) -> str:
    background, colour = STATUS_COLOUR.get(status, ("#ffffff", "#1f2328"))
    return f'<span class="pill" style="background:{background};color:{colour}">{escape(text)}</span>'


def to_html(title: str, matrix: Mapping[str, Any]) -> str:
    """A self-contained page with real colours: open reports/report.html in any browser."""
    counts = "".join(pill(OUTCOME_STATUS.get(k, ""), f"{k} {v}") for k, v in sorted(matrix["counts"].items()))
    rate = pass_rate(matrix["counts"])
    if rate is not None:
        counts += f" pass rate <b>{rate}%</b>"
    if matrix.get("duration"):
        counts += f" · {matrix['duration']}s"
    found = problems(matrix)
    problem_rows = "".join(
        f"<tr><td>{pill(OUTCOME_STATUS[r['outcome']], r['outcome'])}{escape(r['name'])}</td>"
        f'<td>{escape(r["step"] or "-")}</td><td class="error">{escape(r["message"] or "-")}</td>'
        + (
            f'<td><a href="{escape(r["evidence"])}/">{escape(r["evidence"])}</a></td></tr>'
            if r["evidence"]
            else "<td>-</td></tr>"
        )
        for r in found
    )
    problem_table = (
        "<h2>Problems</h2><table><tr><th>Scenario</th><th>Failed step</th><th>Error</th><th>Evidence</th></tr>"
        f"{problem_rows}</table>"
        if found
        else ""
    )
    rows = []
    for row in matrix["requirements"]:
        scenarios = (
            "".join(
                f'<span class="scenario">{pill(OUTCOME_STATUS.get(sc["outcome"], ""), sc["outcome"])}'
                f"{escape(sc['name'])}</span>"
                for sc in row["scenarios"]
            )
            or "-"
        )
        rows.append(
            f"<tr><td><b>{escape(row['id'])}</b> {escape(row['title'])}</td><td>{escape(row['risk'])}</td>"
            f"<td>{scenarios}</td>{colour_cell(row['status'])}</tr>"
        )
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>'
        f"<style>{HTML_STYLE}</style></head><body><h1>Traceability - {escape(title)}</h1>"
        f"<p>{counts or 'no scenarios ran'}</p><table><tr><th>Requirement</th><th>Risk</th><th>Scenarios</th>"
        f"<th>Status</th></tr>{''.join(rows)}</table>{problem_table}</body></html>\n"
    )
