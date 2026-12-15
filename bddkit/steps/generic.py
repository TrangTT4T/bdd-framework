"""Generic steps: write scenarios for ANY website or app without writing code.

Element names are resolved by locators.yaml or found like a user would (see bddkit/drivers).
Every quoted value may hold ``{placeholders}`` (project.yaml ``data:``, generated values such as
``{random email}``, values remembered earlier in the scenario). ``"the 2nd "Buy""`` picks one of
several matches. The full list with examples is in docs/STEPS.md.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then, when

from bddkit.app import App
from bddkit.evidence import slug
from bddkit.project import MissingSecretError

Q = r'"(?P<{}>[^"]*)"'  # one quoted value
NTH = r"(?:the (?P<nth>\d+)(?:st|nd|rd|th) )?"


def q(name: str) -> str:
    return Q.format(name)


def val(app: App, text: str) -> str:
    """Resolve placeholders; a secret that is not set skips the scenario and says what to set."""
    try:
        return app.v(text)
    except MissingSecretError as error:
        pytest.skip(str(error))


def _nth(nth: str | None) -> int:
    return int(nth) if nth else 1


# --- navigation --------------------------------------------------------------------------------
@given(parsers.re(rf"I (?:open|am on|go to) (?:the )?{q('page')}(?: page| screen)?"))
@when(parsers.re(rf"I (?:open|am on|go to) (?:the )?{q('page')}(?: page| screen)?"))
def open_page(app: App, page: str) -> None:
    app.ui.open(app.project.page_path(val(app, page)))


@given(parsers.re(r"I (?:open|am on) the (?:home|start) (?:page|screen)"))
@when(parsers.re(r"I (?:open|go to) the (?:home|start) (?:page|screen)"))
def open_home(app: App) -> None:
    app.ui.open("/")


@when("I go back")
def go_back(app: App) -> None:
    app.ui.back()


@when("I reload the page")
def reload_page(app: App) -> None:
    app.ui.reload()


# --- actions -----------------------------------------------------------------------------------
@given(parsers.re(rf"I (?:click|press|choose) (?:on )?{NTH}{q('target')}"))
@when(parsers.re(rf"I (?:click|press|choose) (?:on )?{NTH}{q('target')}"))
def click(app: App, target: str, nth: str | None) -> None:
    app.ui.click(val(app, target), _nth(nth))


@given(parsers.re(rf"I tap (?:on )?{NTH}{q('target')}"))
@when(parsers.re(rf"I tap (?:on )?{NTH}{q('target')}"))
def tap(app: App, target: str, nth: str | None) -> None:
    app.ui.tap(val(app, target), _nth(nth))


@given(parsers.re(rf"I (?:fill|enter) {q('target')} with {q('value')}"))
@when(parsers.re(rf"I (?:fill|enter) {q('target')} with {q('value')}"))
def fill(app: App, target: str, value: str) -> None:
    app.ui.fill(val(app, target), val(app, value))


@given(parsers.re(rf"I type {q('value')} (?:in|into) {q('target')}"))
@when(parsers.re(rf"I type {q('value')} (?:in|into) {q('target')}"))
def type_into(app: App, target: str, value: str) -> None:
    app.ui.fill(val(app, target), val(app, value))


@given("I fill in the form:")
@when("I fill in the form:")
def fill_form(app: App, datatable: list[list[str]]) -> None:
    """| field | value | rows; a header row "field | value" is optional. Selects work too."""
    rows = datatable[1:] if [c.lower() for c in datatable[0]] == ["field", "value"] else datatable
    for field, value in rows:
        app.ui.set_field(val(app, field), val(app, value))


@when(parsers.re(rf"I clear {q('target')}"))
def clear(app: App, target: str) -> None:
    app.ui.clear(val(app, target))


@given(parsers.re(rf"I select {q('option')} (?:from|in) {q('target')}"))
@when(parsers.re(rf"I select {q('option')} (?:from|in) {q('target')}"))
def select(app: App, option: str, target: str) -> None:
    app.ui.select(val(app, target), val(app, option))


@given(parsers.re(rf"I (?P<action>check|uncheck) {q('target')}"))
@when(parsers.re(rf"I (?P<action>check|uncheck) {q('target')}"))
def check(app: App, action: str, target: str) -> None:
    app.ui.set_checked(val(app, target), checked=action == "check")


@when(parsers.re(r'I press the "(?P<key>[^"]+)" key'))
def press_key(app: App, key: str) -> None:
    app.ui.press_key(key)


@when(parsers.re(rf"I hover over {q('target')}"))
def hover(app: App, target: str) -> None:
    app.ui.hover(val(app, target))


@when(parsers.re(rf"I scroll to {q('target')}"))
def scroll_to(app: App, target: str) -> None:
    app.ui.scroll_to(val(app, target))


@when(parsers.re(rf"I remember the (?:text|value) of {NTH}{q('target')} as {q('name')}"))
def remember(app: App, target: str, name: str, nth: str | None) -> None:
    app.data.remember(name, app.ui.text_of(val(app, target), _nth(nth)))


# --- checks ------------------------------------------------------------------------------------
@then(parsers.re(rf"I should see {q('text')}$"))
@when(parsers.re(rf"I wait until I see {q('text')}$"))
def should_see(app: App, text: str) -> None:
    app.ui.expect_text(val(app, text))


@then(parsers.re(rf"I should not see {q('text')}$"))
def should_not_see(app: App, text: str) -> None:
    app.ui.expect_text(val(app, text), visible=False)


@then(parsers.re(rf"{q('target')} should be (?P<state>visible|hidden|enabled|disabled)"))
def element_state(app: App, target: str, state: str) -> None:
    name = val(app, target)
    if state in {"visible", "hidden"}:
        app.ui.expect_element(name, visible=state == "visible")
    else:
        app.ui.expect_enabled(name, enabled=state == "enabled")


@then(parsers.re(rf"{q('target')} should (?:contain|show) {q('text')}"))
def element_contains(app: App, target: str, text: str) -> None:
    app.ui.expect_element_text(val(app, target), val(app, text))


@then(parsers.re(rf"{q('target')} should have the value {q('value')}"))
def field_value(app: App, target: str, value: str) -> None:
    app.ui.expect_value(val(app, target), val(app, value))


@then(parsers.re(rf"there should be (?P<count>\d+) {q('target')}"))
def count_of(app: App, count: str, target: str) -> None:
    app.ui.expect_count(val(app, target), int(count))


@then(parsers.re(rf"the (?:URL|url|address) should contain {q('fragment')}"))
def url_contains(app: App, fragment: str) -> None:
    app.ui.expect_url(val(app, fragment))


@then(parsers.re(rf"the (?:page )?title should (?P<how>be|contain) {q('title')}"))
def title_is(app: App, how: str, title: str) -> None:
    app.ui.expect_title(val(app, title), exact=how == "be")


@then("the page should fit the screen without sideways scrolling")
def fits_screen(app: App) -> None:
    assert app.ui.fits_screen_width(), "the page is wider than the screen (horizontal scrolling)"


@when(parsers.re(rf"I take a screenshot {q('name')}"))
@then(parsers.re(rf"I take a screenshot {q('name')}"))
def screenshot(app: App, name: str, pytestconfig: pytest.Config) -> None:
    folder = Path(pytestconfig.rootpath, "reports", "screenshots")
    folder.mkdir(parents=True, exist_ok=True)
    app.ui.screenshot(folder / f"{slug(app.settings.label)}-{slug(val(app, name))}.png")
