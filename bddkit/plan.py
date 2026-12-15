"""CI plan: which project runs on which browser/device, as a GitHub Actions matrix.

    python -m bddkit.plan --project all --targets default --suite all --event push

``default`` takes each project's ``ci: targets:`` from project.yaml. Pull requests get a fast
plan: smoke scenarios, first target of each project. Projects with ``serve:`` (offline demos)
already run in the quality job and are left out. Native projects run in their own job.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from bddkit.project import load_project, project_names

# target -> (pytest-playwright --browser, --device)
TARGETS = {
    "chromium": ("chromium", ""),
    "firefox": ("firefox", ""),
    "webkit": ("webkit", ""),
    "Pixel 7": ("chromium", "Pixel 7"),
    "iPhone 15": ("webkit", "iPhone 15"),
}


def plan(projects_dir: Path, project: str, targets: str, suite: str, event: str) -> list[dict[str, str]]:
    names = project_names(projects_dir) if project == "all" else [project]
    include = []
    for name in names:
        loaded = load_project(projects_dir, name)
        if loaded.platform != "web" or (project == "all" and loaded.serve is not None):
            continue
        if targets == "default":
            chosen = list(loaded.ci_targets) or ["chromium"]
        elif targets == "all":
            chosen = list(TARGETS)
        else:
            chosen = [targets]
        if event == "pull_request":
            chosen = chosen[:1]
        for target in chosen:
            if target not in TARGETS:
                raise ValueError(f"{name}: unknown CI target {target!r}; use one of {list(TARGETS)}")
            browser, device = TARGETS[target]
            include.append(
                {
                    "label": f"{name}-{target.replace(' ', '-')}",
                    "project": name,
                    "browser": browser,
                    "device": device,
                    "suite": "smoke" if event == "pull_request" else suite,
                }
            )
    return include


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projects-dir", default="projects")
    parser.add_argument("--project", default="all")
    parser.add_argument("--targets", default="default")
    parser.add_argument("--suite", default="all")
    parser.add_argument("--event", default="push")
    args = parser.parse_args(argv)
    include = plan(Path(args.projects_dir), args.project, args.targets, args.suite, args.event)
    if not include:
        sys.stderr.write("the plan is empty: no web project matches\n")
        return 1
    sys.stdout.write("matrix=" + json.dumps({"include": include}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
