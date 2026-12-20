"""pytest plugin: the ``app`` fixture (browser or native app), trace groups, failure evidence."""

from __future__ import annotations

import contextlib
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from bddkit.app import App
from bddkit.config import Settings
from bddkit.evidence import redact, slug
from bddkit.locators import LocatorMap
from bddkit.plugins.core import settings_of
from bddkit.project import TestData

log = logging.getLogger("bddkit.bdd")
APP_KEY = pytest.StashKey[App]()
_GROUP_OPEN = pytest.StashKey[bool]()


@pytest.fixture(scope="session")
def settings(pytestconfig: pytest.Config) -> Settings:
    return settings_of(pytestconfig)


@pytest.fixture(scope="session")
def locators(settings: Settings) -> LocatorMap:
    return LocatorMap.load(settings.project.locators_file)


@pytest.fixture(scope="session")
def base_url(settings: Settings) -> str:
    """Overrides pytest-base-url: the project decides (or --base-url / BDD_BASE_URL / serve:)."""
    return settings.base_url


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict[str, Any], settings: Settings) -> dict[str, Any]:
    """Same locale and time zone on every machine and in CI: identical formats everywhere."""
    return {**browser_context_args, "base_url": settings.base_url, "locale": "en-US", "timezone_id": "UTC"}


@pytest.fixture(scope="session")
def delete_output_dir() -> None:
    """Disables pytest-playwright's per-worker clean-up of --output: under xdist a late worker
    would delete traces a faster worker saved. The reporting plugin empties reports/ once."""


@pytest.fixture
def test_data(settings: Settings) -> TestData:
    return TestData(settings.project.data)


@pytest.fixture
def app(request: pytest.FixtureRequest, settings: Settings, locators: LocatorMap, test_data: TestData) -> Iterator[App]:
    """The system under test for ONE scenario, in a fresh browser context or app session."""
    if settings.platform == "web":
        yield from _web_app(request, settings, locators, test_data)
    else:
        yield from _mobile_app(request, settings, locators, test_data)


def _web_app(request: pytest.FixtureRequest, settings: Settings, locators: LocatorMap, data: TestData) -> Iterator[App]:
    from playwright.sync_api import expect

    from bddkit.drivers.web import WebDriver
    from bddkit.network import BrowserMonitor

    page = request.getfixturevalue("page")
    page.set_default_timeout(settings.timeout_ms)
    expect.set_options(timeout=settings.timeout_ms)
    monitor = BrowserMonitor(allowed=settings.project.allowed_hosts)
    monitor.attach(page.context)
    app = App(
        settings.project, settings, WebDriver(page, locators, settings.timeout_ms), data, page=page, monitor=monitor
    )
    request.node.stash[APP_KEY] = app
    yield app
    if monitor.blocked:
        log.info("blocked hosts (network.allow): %s", dict(monitor.blocked))


def _mobile_app(
    request: pytest.FixtureRequest, settings: Settings, locators: LocatorMap, data: TestData
) -> Iterator[App]:
    from bddkit.drivers.mobile import MobileDriver, start_session

    try:
        capabilities = settings.project.capabilities(settings.platform)
    except ValueError as error:
        pytest.fail(str(error))
    driver = start_session(settings.appium_server, settings.platform, capabilities)
    driver.implicitly_wait(0)  # every wait is explicit (eventually): implicit waits hide timing
    ui = MobileDriver(driver, settings.platform, locators, settings.timeout_ms)
    ui.bring_app_to_front(capabilities)
    app = App(settings.project, settings, ui, data, driver=driver)
    request.node.stash[APP_KEY] = app
    try:
        yield app
    finally:
        with contextlib.suppress(Exception):
            driver.quit()


# --- Gherkin steps in logs and in the Playwright trace ------------------------
def pytest_bdd_before_scenario(request: pytest.FixtureRequest, feature: Any, scenario: Any) -> None:
    log.info("SCENARIO %s  tags=%s", scenario.name, sorted(scenario.tags))


def pytest_bdd_before_step_call(
    request: pytest.FixtureRequest, feature: Any, scenario: Any, step: Any, step_func: Any, step_func_args: Any
) -> None:
    log.info("  %s %s", step.keyword, step.name)
    app = request.node.stash.get(APP_KEY, None)
    if app is not None and app.page is not None:
        app.page.context.tracing.group(f"{step.keyword} {step.name}")
        request.node.stash[_GROUP_OPEN] = True


def _close_group(request: pytest.FixtureRequest) -> None:
    if not request.node.stash.get(_GROUP_OPEN, False):
        return
    request.node.stash[_GROUP_OPEN] = False
    app = request.node.stash.get(APP_KEY, None)
    if app is not None and app.page is not None:
        with contextlib.suppress(Exception):
            app.page.context.tracing.group_end()


def pytest_bdd_after_step(
    request: pytest.FixtureRequest, feature: Any, scenario: Any, step: Any, step_func: Any, step_func_args: Any
) -> None:
    _close_group(request)


def pytest_bdd_step_error(
    request: pytest.FixtureRequest,
    feature: Any,
    scenario: Any,
    step: Any,
    step_func: Any,
    step_func_args: dict[str, Any],
    exception: Exception,
) -> None:
    """Business-level evidence of the failed step: screenshot, page source (masked), JSON."""
    log.error("FAILED STEP: %s %s -> %s: %s", step.keyword, step.name, type(exception).__name__, exception)
    request.node.user_properties.append(("bdd_failed_step", f"{step.keyword} {step.name}"))
    app = request.node.stash.get(APP_KEY, None)
    if app is not None:
        _save_evidence(request, app, scenario, step, exception)
    _close_group(request)


def _save_evidence(request: pytest.FixtureRequest, app: App, scenario: Any, step: Any, exception: Exception) -> None:
    folder = Path(request.config.rootpath, "reports", "evidence", slug(request.node.name))
    folder.mkdir(parents=True, exist_ok=True)
    request.node.user_properties.append(("bdd_evidence", f"evidence/{folder.name}"))
    base = slug(f"{step.keyword}_{step.name}", limit=60)
    secrets = app.data.secrets()
    try:
        app.ui.screenshot(folder / f"{base}.png")
        suffix = "html" if app.settings.platform == "web" else "xml"
        (folder / f"{base}.{suffix}").write_text(redact(app.ui.source(), secrets), encoding="utf-8")
        where = app.ui.location()
    except Exception as error:  # noqa: BLE001 - the page/app may be gone: keep what we have
        where = f"unavailable: {type(error).__name__}"
    record = {
        "scenario": scenario.name,
        "step": f"{step.keyword} {step.name}",
        **app.settings.public(),
        "error": redact(str(exception), secrets)[:2000],
        "location": redact(where, secrets),
        **(app.monitor.as_dict() if app.monitor else {}),
    }
    (folder / f"{base}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
