from pathlib import Path

import pytest

from bddkit.rules import Requirement, load_registry, runs_on, tag_problems

REGISTRY = {"REQ-1": Requirement("REQ-1", "a", "high"), "REQ-2": Requirement("REQ-2", "b", "low")}


def test_valid_scenario_has_no_problem() -> None:
    assert tag_problems({"REQ-1", "risk-high", "smoke"}, REGISTRY, ()) == []


def test_risk_is_the_highest_of_the_requirements() -> None:
    assert tag_problems({"REQ-1", "REQ-2", "risk-high", "regression"}, REGISTRY, ()) == []
    problems = tag_problems({"REQ-1", "REQ-2", "risk-low", "regression"}, REGISTRY, ())
    assert problems == ["@risk-low but requirements.toml says high for ['REQ-1', 'REQ-2']"]


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"risk-high", "smoke"}, "no @REQ"),
        ({"REQ-9", "risk-high", "smoke"}, "unknown requirement"),
        ({"REQ-1", "smoke"}, "exactly one @risk"),
        ({"REQ-1", "risk-high"}, "exactly one of @smoke/@regression"),
        ({"REQ-1", "risk-high", "smoke", "regression"}, "exactly one of @smoke/@regression"),
        ({"REQ-1", "risk-high", "smoke", "defect-X"}, "unknown defect"),
    ],
)
def test_broken_rules_are_named(tags: set[str], expected: str) -> None:
    assert any(expected in p for p in tag_problems(tags, REGISTRY, ()))


def test_manual_scenarios_need_only_a_requirement() -> None:
    assert tag_problems({"REQ-1", "manual"}, REGISTRY, ()) == []
    assert tag_problems({"REQ-1", "risk-high", "smoke", "defect-X"}, REGISTRY, {"X"}) == []


@pytest.mark.parametrize(
    ("tags", "web", "android", "ios"),
    [
        (set(), True, True, True),
        ({"web"}, True, False, False),
        ({"mobile-app"}, False, True, True),
        ({"mobile-app", "ios"}, False, False, True),
        ({"mobile-app", "android"}, False, True, False),
        ({"web", "android"}, True, True, False),
    ],
)
def test_platform_tags(tags: set[str], web: bool, android: bool, ios: bool) -> None:
    assert (runs_on(tags, "web"), runs_on(tags, "android"), runs_on(tags, "ios")) == (web, android, ios)


def test_registry_validation(tmp_path: Path) -> None:
    path = tmp_path / "requirements.toml"
    path.write_text('[REQ-A]\ntitle = "t"\nrisk = "huge"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="risk 'huge'"):
        load_registry(path)
    path.write_text('[LOGIN-1]\ntitle = "t"\nrisk = "low"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="start with 'REQ-'"):
        load_registry(path)
    assert load_registry(tmp_path / "missing.toml") == {}
