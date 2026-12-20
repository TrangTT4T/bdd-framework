"""pytest plugin: choose the project, load its registers and its own steps, enforce tag rules.

Order at start-up: .env -> project.yaml (+ --env) -> local server if ``serve:`` -> settings ->
markers -> the project's pages/ and steps/ modules (registered as plugins, so their step
definitions sit next to the generic ones).
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import pytest
from dotenv import load_dotenv

from bddkit import devserver
from bddkit.config import Settings, add_options
from bddkit.rules import Requirement, load_registry, requirement_tags, runs_on, tag_problems

SETTINGS_KEY = pytest.StashKey[Settings]()
REGISTRY_KEY = pytest.StashKey[dict[str, Requirement]]()
COVERED_KEY = pytest.StashKey[set[str]]()
PHONE_CONTEXT = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}
_ACTIVE: list[Settings] = []  # read by tests/test_scenarios.py at import (collection) time
STATIC_MARKERS = {
    "smoke": "fast critical checks, run on every change",
    "regression": "the full suite",
    "manual": "not automated: documented gap, skipped",
    "risk-high": "risk score high",
    "risk-medium": "risk score medium",
    "risk-low": "risk score low",
    "web": "runs only in a browser",
    "android": "runs only in the Android app",
    "ios": "runs only in the iOS app",
    "mobile-app": "runs only in the native app (Android or iOS)",
    "phone": "web: runs in a phone-sized touch-screen browser context",
    "not-chromium": "skipped on Chromium (a known tool limitation, explained in the scenario)",
    "not-firefox": "skipped on Firefox (a known tool limitation, explained in the scenario)",
    "not-webkit": "skipped on WebKit (a known tool limitation, explained in the scenario)",
}
BROWSER_LIMIT_PREFIX = "not-"


def pytest_addoption(parser: pytest.Parser) -> None:
    add_options(parser)


def active_settings() -> Settings:
    if not _ACTIVE:
        raise RuntimeError("bddkit is not configured: is bddkit.plugins.core in pytest_plugins?")
    return _ACTIVE[-1]


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    root = Path(config.rootpath)
    load_dotenv(root / ".env")  # local runs; never overrides a variable that is already set
    if config.getoption("help", default=False):
        return
    probe = Settings.from_pytest(config)  # validates options, finds the project
    served = ""
    if probe.project.serve is not None and probe.platform == "web":
        served, _server = devserver.serve(probe.project.serve)
    settings = Settings.from_pytest(config, base_url_override=served) if served else probe
    config.stash[SETTINGS_KEY] = settings
    _ACTIVE.append(settings)
    project = settings.project
    registry = load_registry(project.requirements_file)
    config.stash[REGISTRY_KEY] = registry
    for name, meaning in STATIC_MARKERS.items():
        config.addinivalue_line("markers", f"{name}: {meaning}")
    for req in registry.values():
        config.addinivalue_line("markers", f"{req.id}: {req.title} (risk {req.risk})")
    for defect, title in project.known_defects.items():
        config.addinivalue_line("markers", f"defect-{defect}: known defect - {title}")
    _load_project_code(config, project.folder)


def _load_project_code(config: pytest.Config, folder: Path) -> None:
    """Make ``pages`` and ``steps`` of the project importable and register its step modules."""
    if not (folder / "steps").is_dir():
        return
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    for path in sorted((folder / "steps").glob("*.py")):
        if path.name.startswith("_"):
            continue
        module = importlib.import_module(f"steps.{path.stem}")
        name = f"bddkit-project-steps-{path.stem}"
        if not config.pluginmanager.has_plugin(name):
            config.pluginmanager.register(module, name)


def settings_of(config: pytest.Config) -> Settings:
    return config.stash[SETTINGS_KEY]


def pytest_bdd_apply_tag(tag: str, function: Any) -> bool | None:
    if tag == "manual":
        pytest.mark.manual(function)
        pytest.mark.skip(reason="manual check: not automated")(function)
        return True
    if tag == "phone":
        pytest.mark.phone(function)
        pytest.mark.browser_context_args(**PHONE_CONTEXT)(function)
        return True
    return None  # default: the tag becomes a marker of the same name


def is_scenario(item: pytest.Item) -> bool:
    return "_pytest_bdd_example" in getattr(item, "fixturenames", ())


def scenario_name(item: pytest.Item) -> str:
    """The Gherkin scenario name (pytest-bdd writes "<feature>: <scenario>" into the docstring),
    plus the example row of a Scenario Outline."""
    doc = getattr(getattr(item, "obj", None), "__doc__", None) or ""
    name = doc.split(": ", 1)[1] if ": " in doc else item.name
    params = item.name.partition("[")[2].rstrip("]")
    return f"{name} [{params}]" if params else name


def feature_name(item: pytest.Item) -> str:
    """The ``Feature:`` title, the same on every machine (the docstring holds the file path,
    which differs between the container and the runner), else the file name."""
    from pytest_bdd.scenario import scenario_wrapper_template_registry

    template = scenario_wrapper_template_registry.get(getattr(item, "obj", None))
    if template is not None:
        return template.feature.name or Path(template.feature.filename).name
    doc = getattr(getattr(item, "obj", None), "__doc__", None) or ""
    return Path(doc.split(": ", 1)[0]).name if ": " in doc else ""


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    settings = settings_of(config)
    registry = config.stash[REGISTRY_KEY]
    strict = settings.project.tag_rules == "strict"
    problems: list[str] = []
    covered: set[str] = set()
    keep: list[pytest.Item] = []
    dropped: list[pytest.Item] = []
    for item in items:
        if not is_scenario(item):
            keep.append(item)
            continue
        tags = {marker.name for marker in item.iter_markers()}
        covered.update(requirement_tags(tags))
        if strict:
            problems += [
                f"{scenario_name(item)}: {p}" for p in tag_problems(tags, registry, settings.project.known_defects)
            ]
        for defect in sorted(t for t in tags if t.startswith("defect-")):
            reason = settings.project.known_defects.get(defect.removeprefix("defect-"), "known defect")
            item.add_marker(pytest.mark.xfail(reason=f"{defect}: {reason}", strict=True))
        if settings.platform == "web" and f"{BROWSER_LIMIT_PREFIX}{settings.browser}" in tags:
            # Skipped, not deselected: the report shows it was NOT verified on this browser.
            item.add_marker(pytest.mark.skip(reason=f"@not-{settings.browser}: known tool limitation"))
        item.user_properties.append(("bdd_scenario", scenario_name(item)))
        item.user_properties.append(("bdd_tags", sorted(tags)))
        item.user_properties.append(("bdd_feature", feature_name(item)))
        (keep if runs_on(tags, settings.platform) else dropped).append(item)
    if problems:
        raise pytest.UsageError(
            "Tag rules broken (project.yaml tag_rules: strict):\n  " + "\n  ".join(sorted(set(problems)))
        )
    config.stash[COVERED_KEY] = covered
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = keep


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    """--fail-on-uncovered: every requirement in requirements.toml needs a scenario."""
    config = session.config
    if not config.getoption("fail_on_uncovered") or hasattr(config, "workerinput"):
        return
    covered = config.stash.get(COVERED_KEY, set())
    gaps = [req for req in config.stash[REGISTRY_KEY] if req not in covered]
    if gaps:
        writer = config.get_terminal_writer()
        for req in gaps:
            writer.line(f"Coverage gate: requirement {req} has no scenario", red=True)
        if session.exitstatus in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED):
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
