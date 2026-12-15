"""Merge the traceability.json of several runs into one quality matrix (CI's last job).

    python -m bddkit.matrix all-reports/*/traceability.json > quality-matrix.md

Exit code 1 when any run has an unexpected failure (FAIL) or ran nothing at all: a job in
which every scenario was skipped is not a pass.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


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
            cells.append(row["status"] if row else "")
        lines.append(f"| {project} {req_id} {title} | " + " | ".join(cells) + " |")
    lines += ["", "| Run | Outcomes |", "|---|---|"]
    for label, data in runs:
        counts = data.get("counts", {})
        lines.append(f"| {label} | " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + " |")
        executed = sum(v for k, v in counts.items() if k not in {"skipped", "manual"})
        if counts.get("failed") or executed == 0:
            ok = False
    lines.append("")
    lines.append("Result: " + ("OK" if ok else "**NOT OK** - a run failed or executed no scenario"))
    return "\n".join(lines) + "\n", ok


def main(argv: list[str] | None = None) -> int:
    paths = [Path(p) for p in (sys.argv[1:] if argv is None else argv)]
    text, ok = merge(paths)
    sys.stdout.write(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
