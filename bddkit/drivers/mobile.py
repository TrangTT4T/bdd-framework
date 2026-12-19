"""Appium driver: native Android (UiAutomator2) and iOS (XCUITest) apps.

Finding an element by NAME, when locators.yaml does not list it:
    accessibility id == name  ->  visible text / content-desc (Android) or name/label/value (iOS)
    -> the same, "contains".
Appium has no auto-waiting assertions, so every check polls with ``eventually`` until the UI
timeout and fails with what the screen last showed.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from bddkit.drivers.base import UiDriver
from bddkit.locators import LocatorMap, parse_mobile_selector
from bddkit.waiting import eventually

log = logging.getLogger("bddkit.mobile")


def _xpath_literal(text: str) -> str:
    if "'" not in text:
        return f"'{text}'"
    if '"' not in text:
        return f'"{text}"'
    parts = text.split("'")
    return "concat(" + ', "\'", '.join(f"'{p}'" for p in parts) + ")"


def fallback_queries(name: str, platform: str) -> list[tuple[str, str]]:
    """(strategy, value) pairs tried for a name that is not in locators.yaml. Pure; unit-tested."""
    lit = _xpath_literal(name)
    if platform == "android":
        exact = f"//*[@text={lit} or @content-desc={lit}]"
        loose = f"//*[contains(@text, {lit}) or contains(@content-desc, {lit})]"
    else:
        exact = f"//*[@name={lit} or @label={lit} or @value={lit}]"
        loose = f"//*[contains(@name, {lit}) or contains(@label, {lit})]"
    return [("accessibility id", name), ("xpath", exact), ("xpath", loose)]


SUMMARY_LIMIT = 40


def visible_texts(page_source: str, platform: str) -> list[str]:
    """The texts a person sees on the screen, in screen order, from an Appium page source.

    Used in failure messages, like Playwright's aria snapshot on the web. Pure; unit-tested.
    """
    try:
        root = ElementTree.fromstring(page_source)  # noqa: S314 - the app under test's own UI tree
    except ElementTree.ParseError:
        return []
    keys = ("text", "content-desc") if platform == "android" else ("label", "name", "value")
    seen: list[str] = []
    for node in root.iter():
        if node.get("displayed", node.get("visible", "true")) == "false":
            continue
        for key in keys:
            value = (node.get(key) or "").strip()
            if value and value not in seen:
                seen.append(value)
                break
    return seen[:SUMMARY_LIMIT]


class MobileDriver(UiDriver):
    def __init__(self, driver: Any, platform: str, locators: LocatorMap, timeout_ms: int) -> None:
        self.driver = driver
        self.platform = platform
        self.locators = locators
        self.timeout_s = timeout_ms / 1000

    # --- finding ------------------------------------------------------------
    def queries(self, target: str) -> list[tuple[str, str]]:
        mapped = self.locators.lookup(target, self.platform)
        if mapped is not None:
            parsed = parse_mobile_selector(mapped)
            if parsed is None:
                raise ValueError(
                    f"locators.yaml: '{target}' -> '{mapped}' needs a strategy, e.g. 'accessibility id=...'"
                )
            return [parsed]
        parsed = parse_mobile_selector(target)
        return [parsed] if parsed else fallback_queries(target, self.platform)

    def find_all(self, target: str) -> list[Any]:
        for strategy, value in self.queries(target):
            found = [e for e in self.driver.find_elements(strategy, value) if _displayed(e)]
            if found:
                return found
        return []

    def screen_summary(self) -> str:
        """Where the app is and what it shows: appended to every failed check."""
        try:
            texts = visible_texts(str(self.driver.page_source), self.platform)
        except Exception as error:  # noqa: BLE001 - the session may be gone; say so instead
            return f"(screen unavailable: {type(error).__name__})"
        return f"screen: {self.location()}; it shows {texts}"

    def _wait(self, probe: Any, predicate: Any, description: str) -> Any:
        try:
            return eventually(probe, predicate, timeout_s=self.timeout_s, description=description)
        except AssertionError as error:
            raise AssertionError(f"{error}\n{self.screen_summary()}") from None

    def find(self, target: str, nth: int = 1) -> Any:
        found = self._wait(
            lambda: self.find_all(target),
            lambda elements: len(elements) >= nth,
            f"element '{target}'"
            + (f" #{nth}" if nth > 1 else "")
            + " (add it to locators.yaml if the name differs on screen)",
        )
        return found[nth - 1]

    def bring_app_to_front(self, capabilities: dict[str, Any]) -> None:
        """Make sure the app under test, not the home screen, is in front after the session starts.

        Appium normally launches it; when it does not (seen with noReset on a fresh emulator),
        every step would fail with "not found" on the launcher.
        """
        app_id = capabilities.get("appium:appPackage") or capabilities.get("appium:bundleId")
        if not app_id:
            return  # an "app" path: Appium installs and starts it; nothing to compare with
        if self.platform == "android":
            in_front = str(getattr(self.driver, "current_package", "") or "")
            if in_front == app_id:
                return
            log.warning("%s is not in front after the session started (%s is); activating it", app_id, in_front)
        self.driver.activate_app(app_id)

    # --- navigation ---------------------------------------------------------
    def open(self, path_or_url: str) -> None:
        """Mobile: 'open' starts an activity (Android ``package/.Activity``) or a deep link."""
        if path_or_url in {"/", "", "home"}:
            return  # the app is already open on its start screen
        if "://" in path_or_url:
            self.driver.get(path_or_url)
            return
        if self.platform == "android" and "/" in path_or_url:
            package, activity = path_or_url.split("/", 1)
            self.driver.execute_script("mobile: startActivity", {"component": f"{package}/{activity}"})
            return
        raise ValueError(
            f"on {self.platform}, open a deep link (scheme://...) or package/.Activity, not {path_or_url!r}"
        )

    def back(self) -> None:
        self.driver.back()

    # --- actions ------------------------------------------------------------
    def click(self, target: str, nth: int = 1) -> None:
        self.find(target, nth).click()

    def fill(self, target: str, value: str) -> None:
        element = self.find(target)
        element.clear()
        element.send_keys(value)

    def clear(self, target: str) -> None:
        self.find(target).clear()

    def set_checked(self, target: str, *, checked: bool) -> None:
        element = self.find(target)
        state = str(element.get_attribute("checked") or element.get_attribute("value") or "").lower()
        if (state in {"true", "1"}) != checked:
            element.click()

    def press_key(self, key: str) -> None:
        if key.lower() == "back":
            self.driver.back()
        elif key.lower() in {"enter", "return"} and self.platform == "android":
            self.driver.press_keycode(66)
        else:
            raise ValueError(f"key {key!r} is not supported on {self.platform}; use Back or Enter")

    def scroll_to(self, target: str) -> None:
        if self.platform == "android":
            lit = target.replace('"', '\\"')
            self.driver.find_element(
                "-android uiautomator",
                f'new UiScrollable(new UiSelector().scrollable(true)).scrollTextIntoView("{lit}")',
            )
        else:
            self.driver.execute_script(
                "mobile: scroll", {"direction": "down", "predicateString": f"label == '{target}'"}
            )

    # --- reading and checking -----------------------------------------------
    def text_of(self, target: str, nth: int = 1) -> str:
        element = self.find(target, nth)
        return str(element.text or element.get_attribute("value") or "").strip()

    def expect_text(self, text: str, *, visible: bool = True) -> None:
        self._wait(
            lambda: bool(self.find_all(text)) or text in self.driver.page_source,
            lambda shown: shown == visible,
            f"the screen should {'' if visible else 'not '}show '{text}'",
        )

    def expect_element(self, target: str, *, visible: bool = True) -> None:
        self._wait(
            lambda: len(self.find_all(target)),
            lambda n: (n > 0) == visible,
            f"'{target}' should {'' if visible else 'not '}be visible",
        )

    def expect_element_text(self, target: str, text: str) -> None:
        self._wait(
            lambda: self.text_of(target),
            lambda shown: text in shown,
            f"'{target}' should contain '{text}'",
        )

    def expect_value(self, target: str, value: str) -> None:
        self.expect_element_text(target, value)

    def expect_enabled(self, target: str, *, enabled: bool) -> None:
        self._wait(
            lambda: self.find(target).is_enabled(),
            lambda state: state == enabled,
            f"'{target}' should be {'enabled' if enabled else 'disabled'}",
        )

    def expect_count(self, target: str, count: int) -> None:
        self._wait(
            lambda: len(self.find_all(target)),
            lambda n: n == count,
            f"number of '{target}'",
        )

    # --- evidence -----------------------------------------------------------
    def screenshot(self, path: Path) -> None:
        self.driver.get_screenshot_as_file(str(path))

    def source(self) -> str:
        return str(self.driver.page_source)

    def location(self) -> str:
        try:
            return str(self.driver.current_activity)
        except Exception:  # noqa: BLE001 - iOS has no activity; the bundle is enough
            return self.platform


def _displayed(element: Any) -> bool:
    try:
        return bool(element.is_displayed())
    except Exception:  # noqa: BLE001 - a stale element is simply not there any more
        return False


def start_session(server: str, platform: str, capabilities: dict[str, Any]) -> Any:
    """A new Appium session (import here: web-only installs do not need the Appium client)."""
    from appium import webdriver

    if platform == "android":
        from appium.options.android import UiAutomator2Options

        options: Any = UiAutomator2Options().load_capabilities(capabilities)
    else:
        from appium.options.ios import XCUITestOptions

        options = XCUITestOptions().load_capabilities(capabilities)
    log.info("Appium session on %s (%s)", server, platform)
    return webdriver.Remote(server, options=options)
