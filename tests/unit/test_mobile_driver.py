"""The Appium driver's logic against a fake Appium session (no emulator needed)."""

from __future__ import annotations

from typing import Any

import pytest

from bddkit.drivers.mobile import MobileDriver, fallback_queries
from bddkit.locators import LocatorMap


class FakeElement:
    def __init__(self, text: str, *, displayed: bool = True, checked: bool = False) -> None:
        self.text = text
        self.displayed = displayed
        self.checked = checked
        self.clicks = 0
        self.keys = ""

    def is_displayed(self) -> bool:
        return self.displayed

    def is_enabled(self) -> bool:
        return True

    def click(self) -> None:
        self.clicks += 1
        self.checked = not self.checked

    def clear(self) -> None:
        self.keys = ""

    def send_keys(self, value: str) -> None:
        self.keys += value

    def get_attribute(self, name: str) -> str:
        return "true" if name == "checked" and self.checked else ""


class FakeAppium:
    def __init__(self, elements: dict[tuple[str, str], list[FakeElement]]) -> None:
        self.elements = elements
        self.queries: list[tuple[str, str]] = []
        self.page_source = "<hierarchy/>"

    def find_elements(self, strategy: str, value: str) -> list[Any]:
        self.queries.append((strategy, value))
        return self.elements.get((strategy, value), [])


def driver(elements: dict[tuple[str, str], list[FakeElement]], locators: dict[str, Any] | None = None) -> MobileDriver:
    return MobileDriver(FakeAppium(elements), "android", LocatorMap.from_mapping(locators or {}), timeout_ms=300)


def test_a_name_is_found_by_accessibility_id_first() -> None:
    login = FakeElement("Login")
    ui = driver({("accessibility id", "Login"): [login]})
    ui.click("Login")
    assert login.clicks == 1


def test_a_name_falls_back_to_visible_text() -> None:
    display = FakeElement("Display")
    exact_text = fallback_queries("Display", "android")[1]
    ui = driver({exact_text: [display]})
    ui.tap("Display")
    assert display.clicks == 1


def test_locators_yaml_wins_and_hidden_elements_do_not_count() -> None:
    hidden, shown = FakeElement("ok", displayed=False), FakeElement("ok")
    ui = driver({("id", "app:id/ok"): [hidden, shown]}, {"OK": {"android": "id=app:id/ok"}})
    ui.click("OK")
    assert (hidden.clicks, shown.clicks) == (0, 1)
    ui.expect_count("OK", 1)


def test_nth_and_fill_and_check() -> None:
    first, second = FakeElement("a"), FakeElement("b")
    ui = driver({("accessibility id", "Field"): [first, second]})
    ui.fill("Field", "hello")
    assert first.keys == "hello"
    assert ui.text_of("Field", nth=2) == "b"
    ui.set_checked("Field", checked=True)
    ui.set_checked("Field", checked=True)
    assert first.clicks == 1, "checking twice clicks once"


def test_missing_element_fails_with_a_hint() -> None:
    with pytest.raises(AssertionError, match=r"element 'Nope'.*add it to locators\.yaml"):
        driver({}).click("Nope")


def test_xpath_literals_with_quotes() -> None:
    queries = fallback_queries('It\'s "new"', "ios")
    assert queries[1][1].startswith("//*[@name=concat(")


def test_web_only_actions_say_so() -> None:
    with pytest.raises(NotImplementedError, match="not available on android"):
        driver({}).select("Topic", "Sales")


ANDROID_SOURCE = """<hierarchy>
  <node text="" content-desc="" displayed="true">
    <node text="Welcome to Android" displayed="true"/>
    <node text="" content-desc="Start" displayed="true"/>
    <node text="Hidden" displayed="false"/>
    <node text="Welcome to Android" displayed="true"/>
  </node>
</hierarchy>"""


def test_visible_texts_from_a_page_source() -> None:
    from bddkit.drivers.mobile import visible_texts

    assert visible_texts(ANDROID_SOURCE, "android") == ["Welcome to Android", "Start"]
    assert visible_texts('<AppiumAUT><XCUIElementTypeButton label="General" visible="true"/></AppiumAUT>', "ios") == [
        "General"
    ]
    assert visible_texts("not xml", "android") == []


def test_a_failed_check_says_what_the_screen_shows() -> None:
    ui = driver({})
    ui.driver.page_source = ANDROID_SOURCE
    ui.driver.current_activity = ".SetupWizardActivity"
    with pytest.raises(
        AssertionError, match=r"screen: \.SetupWizardActivity; it shows \['Welcome to Android', 'Start'\]"
    ):
        ui.expect_text("Network & internet")


def test_the_app_under_test_is_brought_to_the_front() -> None:
    ui = driver({})
    activated: list[str] = []
    ui.driver.activate_app = activated.append
    ui.driver.current_package = "com.google.android.apps.nexuslauncher"
    ui.bring_app_to_front({"appium:appPackage": "com.android.settings"})
    assert activated == ["com.android.settings"]
    ui.driver.current_package = "com.android.settings"
    ui.bring_app_to_front({"appium:appPackage": "com.android.settings"})
    ui.bring_app_to_front({"appium:app": "builds/app.apk"})
    assert activated == ["com.android.settings"], "no second activation; nothing to do for an app path"
