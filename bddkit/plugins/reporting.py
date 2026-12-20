"""pytest plugin: JSON logs, flaky detection, traceability, run record and manifest.

Runs on the xdist controller (or the single process): it receives every worker's reports.
"""

from __future__ import annotations

import json
import logging
import os
import platform as host_platform
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import pytest

from bddkit import traceability
from bddkit.evidence import JsonLineFormatter, RedactingFilter, reset_folder, write_manifest
from bddkit.flaky import RERUN, FlakyTracker, first_line
from bddkit.plugins.core import REGISTRY_KEY, settings_of
from bddkit.project import TestData

RESULTS_KEY = pytest.StashKey[dict[str, traceability.Result]]()
FLAKY_KEY = pytest.StashKey[FlakyTracker]()
STARTED_KEY = pytest.StashKey[datetime]()


def _reports(config: pytest.Config) -> Path:
    return Path(config.rootpath, "reports")


def _is_controller(config: pytest.Config) -> bool:
    return not hasattr(config, "workerinput")


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption("help", default=False) or config.getoption("collectonly", default=False):
        return
    reports = _reports(config)
    if _is_controller(config):
        reset_folder(reports)  # the evidence of exactly ONE run
    config.stash[RESULTS_KEY] = {}
    config.stash[FLAKY_KEY] = FlakyTracker()
    config.stash[STARTED_KEY] = datetime.now(tz=UTC)
    settings = settings_of(config)
    secrets = TestData(settings.project.data).secrets()
    worker = getattr(config, "workerinput", {}).get("workerid", "main")
    handler = logging.FileHandler(reports / f"log-{worker}.jsonl", encoding="utf-8")
    handler.setFormatter(JsonLineFormatter(secrets, {"worker": worker, "run": settings.label}))
    handler.addFilter(RedactingFilter(secrets))
    handler.setLevel(logging.INFO)
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
    for name in ("bddkit",):
        logging.getLogger(name).addFilter(RedactingFilter(secrets))


def _properties(report: pytest.TestReport) -> dict[str, Any]:
    return dict(report.user_properties)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    config = _CONFIG[-1] if _CONFIG else None
    if config is None or RESULTS_KEY not in config.stash:
        return
    props = _properties(report)
    if "bdd_scenario" not in props:
        return  # not a BDD scenario (unit tests)
    tracker = config.stash[FLAKY_KEY]
    tags = frozenset(props.get("bdd_tags", ()))
    outcome = None
    message = ""
    if report.outcome == RERUN:
        tracker.failed_once(report.nodeid, report.longreprtext)
        return
    if hasattr(report, "wasxfail"):
        outcome = "known-defect" if report.skipped else "failed"  # a strict XPASS fails: the defect is fixed
        message = str(report.wasxfail)
    elif report.when == "call":
        outcome = tracker.final_outcome(report.nodeid, report.outcome)
    elif report.outcome in {"failed", "skipped"}:  # set-up or tear-down
        if report.when == "teardown" and report.nodeid in config.stash[RESULTS_KEY] and report.outcome == "skipped":
            return
        outcome = report.outcome
    if outcome is None:
        return
    if outcome == "skipped" and "manual" in tags:
        outcome = "manual"
    if report.failed or report.skipped:
        longrepr = report.longrepr
        message = message or (str(longrepr[2]) if isinstance(longrepr, tuple) else first_line(report.longreprtext))
    if outcome == "flaky":
        message = tracker.flaky.get(report.nodeid, "")
    previous = config.stash[RESULTS_KEY].get(report.nodeid)
    duration = report.duration + (previous.duration if previous else 0.0)
    config.stash[RESULTS_KEY][report.nodeid] = traceability.Result(
        report.nodeid,
        str(props["bdd_scenario"]),
        tags,
        outcome,
        message.strip()[:300],
        feature=str(props.get("bdd_feature", "")),
        step=str(props.get("bdd_failed_step", "")) if outcome in traceability.PROBLEM_OUTCOMES else "",
        evidence=str(props.get("bdd_evidence", "")) if outcome in traceability.PROBLEM_OUTCOMES else "",
        duration=duration,
    )


_CONFIG: list[pytest.Config] = []


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart(session: pytest.Session) -> None:
    _CONFIG.append(session.config)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    config = session.config
    if not _is_controller(config) or RESULTS_KEY not in config.stash:
        return
    settings = settings_of(config)
    reports = _reports(config)
    results = list(config.stash[RESULTS_KEY].values())
    matrix = traceability.build(config.stash[REGISTRY_KEY], results)
    matrix.update({"project": settings.project.name, "label": settings.label})
    (reports / "traceability.json").write_text(json.dumps(matrix, indent=2), encoding="utf-8")
    title = f"{settings.project.title} ({settings.label})"
    (reports / "traceability.md").write_text(traceability.to_markdown(title, matrix), encoding="utf-8")
    (reports / "report.html").write_text(traceability.to_html(title, matrix), encoding="utf-8")
    run = {
        **settings.public(),
        "label": settings.label,
        "started": config.stash[STARTED_KEY].isoformat(timespec="seconds"),
        "finished": datetime.now(tz=UTC).isoformat(timespec="seconds"),
        "exit_status": int(exitstatus),
        "counts": matrix["counts"],
        "flaky": config.stash[FLAKY_KEY].flaky,
        "failures": {r.scenario: r.message for r in results if r.outcome == "failed"},
        "versions": {name: _version(name) for name in ("pytest", "pytest-bdd", "playwright", "Appium-Python-Client")},
        "python": host_platform.python_version(),
        "ci": {k: os.environ[k] for k in ("GITHUB_SHA", "GITHUB_REF_NAME", "GITHUB_RUN_ID") if k in os.environ},
    }
    (reports / "run.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
    for handler in list(logging.getLogger().handlers):
        if isinstance(handler, logging.FileHandler):
            handler.flush()
    write_manifest(reports)


def pytest_terminal_summary(terminalreporter: Any, exitstatus: int, config: pytest.Config) -> None:
    if FLAKY_KEY not in config.stash or not _is_controller(config):
        return
    flaky = config.stash[FLAKY_KEY].flaky
    if flaky:
        terminalreporter.section("FLAKY: failed, then passed on the rerun (not counted as PASS)", yellow=True)
        for nodeid, failure in flaky.items():
            terminalreporter.line(f"{nodeid}\n    first failure: {failure}")
    terminalreporter.line(f"reports: {_reports(config)}/report.html, traceability.md, run.json, junit.xml, evidence/")


def _version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None
