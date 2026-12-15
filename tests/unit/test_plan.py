from pathlib import Path

import pytest

from bddkit.plan import plan

PROJECTS = Path(__file__).resolve().parents[2] / "projects"


def test_default_plan_uses_each_projects_targets_and_skips_local_and_native() -> None:
    labels = {row["label"] for row in plan(PROJECTS, "all", "default", "all", "push")}
    assert "blazedemo-iPhone-15" in labels
    assert "shopify-demo-Pixel-7" in labels
    assert not any(label.startswith(("local-demo", "settings-app")) for label in labels)


def test_pull_requests_get_smoke_on_the_first_target() -> None:
    rows = plan(PROJECTS, "blazedemo", "default", "all", "pull_request")
    assert rows == [
        {"label": "blazedemo-chromium", "project": "blazedemo", "browser": "chromium", "device": "", "suite": "smoke"}
    ]


def test_a_chosen_project_and_target() -> None:
    rows = plan(PROJECTS, "local-demo", "iPhone 15", "smoke", "workflow_dispatch")
    assert [(r["browser"], r["device"], r["suite"]) for r in rows] == [("webkit", "iPhone 15", "smoke")]
    with pytest.raises(ValueError, match="unknown CI target"):
        plan(PROJECTS, "blazedemo", "Nokia 3310", "all", "push")
