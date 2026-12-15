"""Every project: project.yaml loads, features parse, tag rules hold, every requirement has a
scenario (--fail-on-uncovered). Collection only: no browser, no device, no network."""

import subprocess
import sys
from pathlib import Path

import pytest

from bddkit.project import load_project, project_names

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("name", project_names(ROOT / "projects"))
def test_project_collects_cleanly(name: str) -> None:
    platform = load_project(ROOT / "projects", name).platform
    result = subprocess.run(  # noqa: S603 - our own interpreter and arguments
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_scenarios.py",
            "--project",
            name,
            "--platform",
            platform,
            "--collect-only",
            "-q",
            "--fail-on-uncovered",
            "-p",
            "no:cacheprovider",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    assert "tests collected" in result.stdout or "test collected" in result.stdout
