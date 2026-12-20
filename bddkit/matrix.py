"""Merge the traceability.json of several runs into one quality matrix (CI's last job).

    python -m bddkit.matrix all-reports/*/traceability.json > quality-matrix.md

Exit code 1 when any run has an unexpected failure (FAIL) or ran nothing at all: a job in
which every scenario was skipped is not a pass.
"""

from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path
from typing import Any

from bddkit.traceability import HTML_STYLE, OUTCOME_ICON, badge, colour_cell, counts_line


def merge(paths: list[Path]) -> tuple[str, bool]:
    runs = []
    for path in sorted(paths):
        data = json.loads(path.read_text(encoding="utf-8"))
        runs.append((data.get("label", path.parent.name), data))
    if not runs:
        return "No traceability.json found: nothing ran.\n", False
    requirement_ids: dict[str, str] = {}
    for _, data in runs:
        for row in data["requirements"]:
            requirement_ids.setdefault(f"{data.get('project', '')} {row['id']}", row["title"])
    header = "| Requirement | " + " | ".join(label for label, _ in runs) + " |"
    lines = ["## Quality matrix", "", header, "|---|" + "---|" * len(runs)]
    ok = True
    for key, title in requirement_ids.items():
        project, req_id = key.split(" ", 1)
        cells = []
        for _, data in runs:
            if data.get("project", "") != project:
                cells.append("")
                continue
            row = next((r for r in data["requirements"] if r["id"] == req_id), None)
            cells.append(badge(row["status"]) if row else "")
        lines.append(f"| {project} {req_id} {title} | " + " | ".join(cells) + " |")
    lines += ["", "| Run | Outcomes |", "|---|---|"]
    for label, data in runs:
        counts = data.get("counts", {})
        lines.append(f"| {label} | {counts_line(counts)} |")
        executed = sum(v for k, v in counts.items() if k not in {"skipped", "manual"})
        if counts.get("failed") or executed == 0:
            ok = False
    lines += problems_section(paths)
    lines.append("")
    lines.append("Result: " + ("🟢 **OK**" if ok else "🔴 **NOT OK** - a run failed or executed no scenario"))
    return "\n".join(lines) + "\n", ok


def problems_section(paths: list[Path]) -> list[str]:
    """Every failing or flaky scenario once, with the targets it failed on."""
    from bddkit.issues import collect, load_runs

    found = collect(load_runs(paths), ("failed", "flaky"))
    if not found:
        return []
    lines = ["", "### Problems", "", "| Scenario | Targets | First error |", "|---|---|---|"]
    for f in sorted(found, key=lambda f: (f.outcome != "failed", f.project, f.scenario)):
        first = next(iter(sorted(f.targets.items())))[1]
        error = " ".join((first.get("message") or "-").split())[:160].replace("|", "\\|")
        targets = ", ".join(f"{OUTCOME_ICON[r['outcome']]} {label}" for label, r in sorted(f.targets.items()))
        name = f"{f.project}: {f.scenario}".replace("|", "\\|")
        lines.append(f"| {name} | {targets} | {error} |")
    return lines


def merge_html(paths: list[Path]) -> str:
    """The same matrix as a page with real colours (CI artifact quality-matrix.html)."""
    runs: list[tuple[str, dict[str, Any]]] = []
    for path in sorted(paths):
        data = json.loads(path.read_text(encoding="utf-8"))
        runs.append((data.get("label", path.parent.name), data))
    head = "".join(f"<th>{escape(label)}</th>" for label, _ in runs)
    keys: dict[tuple[str, str], str] = {}
    for _, data in runs:
        for row in data["requirements"]:
            keys.setdefault((data.get("project", ""), row["id"]), row["title"])
    body = []
    for (project, req_id), title in keys.items():
        cells = []
        for _, data in runs:
            row = next((r for r in data["requirements"] if r["id"] == req_id), None)
            cells.append(colour_cell(row["status"]) if row and data.get("project", "") == project else "<td></td>")
        body.append(f"<tr><td><b>{escape(project)} {escape(req_id)}</b> {escape(title)}</td>{''.join(cells)}</tr>")
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Quality matrix</title>'
        f"<style>{HTML_STYLE}</style></head><body><h1>Quality matrix</h1><table><tr><th>Requirement</th>{head}</tr>"
        f"{''.join(body)}</table></body></html>\n"
    )


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    html_out = None
    if "--html" in args:
        index = args.index("--html")
        html_out = Path(args[index + 1])
        del args[index : index + 2]
    paths = [Path(p) for p in args]
    text, ok = merge(paths)
    sys.stdout.write(text)
    if html_out is not None and paths:
        html_out.write_text(merge_html(paths), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
