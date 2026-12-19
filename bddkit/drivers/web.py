"""Playwright driver: desktop browsers and mobile browsers (device emulation, touch).

Finding an element by NAME, when locators.yaml does not list it, tries what a user sees, in
order, and takes the first that shows a visible element:

    click: button, link, tab, menu item, checkbox, radio (accessible name) -> exact text ->
           title -> alt text -> data-testid / id / name
    fill:  label -> placeholder -> textbox / combobox / spinbutton name -> id / name

Exact matches first, then case-insensitive "contains". Polls until the UI timeout, so content
that appears late is found without any sleep. Several matches: the first visible one, and a
warning that names the count (pick one with "the 2nd ..." or add it to locators.yaml).
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from pathlib import Path

from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from bddkit.drivers.base import UiDriver
from bddkit.locators import LocatorMap, is_raw_web_selector

log = logging.getLogger("bddkit.web")
POLL_MS = 150
CLICK_ROLES = ("button", "link", "tab", "menuitem", "checkbox", "radio", "option", "switch")
TAP_PROBE_MS = 3000
FIELD_ROLES = ("textbox", "combobox", "spinbutton", "searchbox", "listbox")


class ElementNotFoundError(AssertionError):
    pass


class WebDriver(UiDriver):
    platform = "web"

    def __init__(self, page: Page, locators: LocatorMap, timeout_ms: int) -> None:
        self.page = page
        self.locators = locators
        self.timeout_ms = timeout_ms

    # --- finding ------------------------------------------------------------
    def find(self, target: str, *, kind: str = "click", nth: int = 1) -> Locator:
        """The element ``target`` names (see the module doc), waiting for it to be visible."""
        mapped = self.locators.lookup(target, "web")
        if mapped is not None or is_raw_web_selector(target):
            locator = self.page.locator(mapped or target)
            return locator.nth(nth - 1) if nth > 1 else locator.first
        strategies = self._strategies(target, kind)
        deadline = self._now() + self.timeout_ms
        while True:
            for description, make in strategies:
                visible = make().filter(visible=True)
                count = visible.count()
                if count >= nth:
                    if count > 1 and nth == 1:
                        log.warning("'%s' matches %d elements (%s); using the first", target, count, description)
                    return visible.nth(nth - 1)
            if self._now() >= deadline:
                tried = ", ".join(d for d, _ in strategies)
                raise ElementNotFoundError(
                    f"no visible element for '{target}'"
                    + (f" (#{nth})" if nth > 1 else "")
                    + f" within {self.timeout_ms} ms. Tried: {tried}. "
                    f"Add '{target}' to locators.yaml with a selector."
                )
            self.page.wait_for_timeout(POLL_MS)

    def _strategies(self, name: str, kind: str) -> list[tuple[str, Callable[[], Locator]]]:
        p = self.page
        loose = re.compile(re.escape(name), re.IGNORECASE)
        attr = name.replace("'", "\\'")
        by_attr = f"[data-testid='{attr}'], [data-test='{attr}'], [id='{attr}'], [name='{attr}']"
        if kind == "field":
            exact: list[tuple[str, Callable[[], Locator]]] = [
                ("label", lambda: p.get_by_label(name, exact=True)),
                ("placeholder", lambda: p.get_by_placeholder(name, exact=True)),
                *[(f"role {r}", lambda r=r: p.get_by_role(r, name=name, exact=True)) for r in FIELD_ROLES],
                ("id/name", lambda: p.locator(by_attr)),
            ]
            relaxed: list[tuple[str, Callable[[], Locator]]] = [
                ("label~", lambda: p.get_by_label(loose)),
                ("placeholder~", lambda: p.get_by_placeholder(loose)),
            ]
        else:
            exact = [
                *[(f"role {r}", lambda r=r: p.get_by_role(r, name=name, exact=True)) for r in CLICK_ROLES],
                ("text", lambda: p.get_by_text(name, exact=True)),
                ("title", lambda: p.get_by_title(name, exact=True)),
                ("alt text", lambda: p.get_by_alt_text(name, exact=True)),
                ("data-testid/id/name", lambda: p.locator(by_attr)),
            ]
            relaxed = [
                ("button~", lambda: p.get_by_role("button", name=loose)),
                ("link~", lambda: p.get_by_role("link", name=loose)),
                ("text~", lambda: p.get_by_text(loose)),
            ]
        return exact + relaxed

    @staticmethod
    def _now() -> float:
        return time.monotonic() * 1000

    # --- navigation ---------------------------------------------------------
    def open(self, path_or_url: str) -> None:
        self.page.goto(path_or_url)

    def back(self) -> None:
        self.page.go_back()

    def reload(self) -> None:
        self.page.reload()

    # --- actions ------------------------------------------------------------
    def click(self, target: str, nth: int = 1) -> None:
        self.find(target, nth=nth).click()

    def tap(self, target: str, nth: int = 1) -> None:
        element = self.find(target, nth=nth)
        if not self._has_touch():
            element.click()
            return
        try:
            element.tap(trial=True, timeout=TAP_PROBE_MS)  # actionability + hit-target check only
        except PlaywrightTimeoutError as error:
            if _whole_page_intercepts(str(error)):
                # Seen with WebKit on pages without <meta name="viewport">: the page is zoomed out and
                # the emulated touch lands elsewhere. Forcing the tap does not help (it misses too),
                # so say what is wrong instead of failing later with a confusing assertion.
                raise ElementNotFoundError(
                    f"cannot tap '{target}': the browser says the whole <html> page covers it. With WebKit "
                    "this happens on pages without <meta name='viewport'> (zoomed out on a phone). Tag the "
                    "scenario @not-webkit (a tool limitation) or use --device with chromium."
                ) from None
        element.tap()

    def _has_touch(self) -> bool:
        return bool(self.page.evaluate("'ontouchstart' in window || navigator.maxTouchPoints > 0"))

    def fill(self, target: str, value: str) -> None:
        field = self.find(target, kind="field")
        field.fill(value)
        expect(field, f"'{target}' should keep the typed text").to_have_value(value, timeout=2000)

    def clear(self, target: str) -> None:
        self.find(target, kind="field").clear()

    def select(self, target: str, option: str) -> None:
        self._select(self.find(target, kind="field"), target, option)

    def _select(self, field: Locator, target: str, option: str) -> None:
        """Choose by visible label, else by value; the error lists the options there are."""
        labels = [text.strip() for text in field.locator("option").all_inner_texts()]
        values = [str(v) for v in field.locator("option").evaluate_all("os => os.map(o => o.value)")]
        if option in labels:
            field.select_option(label=option)
        elif option in values:
            field.select_option(value=option)
        else:
            raise ElementNotFoundError(f"'{target}' has no option '{option}'; it offers {labels}")

    def set_field(self, target: str, value: str) -> None:
        field = self.find(target, kind="field")
        if field.evaluate("e => e.tagName") == "SELECT":
            self._select(field, target, value)
        else:
            field.fill(value)
            expect(field, f"'{target}' should keep the typed text").to_have_value(value, timeout=2000)

    def set_checked(self, target: str, *, checked: bool) -> None:
        self.find(target).set_checked(checked)

    def press_key(self, key: str) -> None:
        self.page.keyboard.press(key)

    def hover(self, target: str) -> None:
        self.find(target).hover()

    def scroll_to(self, target: str) -> None:
        self.find(target).scroll_into_view_if_needed()

    # --- reading and checking -----------------------------------------------
    def text_of(self, target: str, nth: int = 1) -> str:
        element = self.find(target, kind="any", nth=nth)
        tag = element.evaluate("e => e.tagName")
        if tag in {"INPUT", "TEXTAREA", "SELECT"}:
            return element.input_value()
        return element.inner_text().strip()

    def expect_text(self, text: str, *, visible: bool = True) -> None:
        matches = self.page.get_by_text(text)
        if visible:
            expect(matches.filter(visible=True).first, f"the page should show '{text}'").to_be_visible()
        else:
            expect(matches.filter(visible=True), f"the page should not show '{text}'").to_have_count(0)

    def expect_element(self, target: str, *, visible: bool = True) -> None:
        if visible:
            expect(self.find(target, kind="any")).to_be_visible()
            return
        mapped = self.locators.lookup(target, "web")
        locator = (
            self.page.locator(mapped or target)
            if mapped or is_raw_web_selector(target)
            else (
                self.page.get_by_role("button", name=target, exact=True)
                .or_(self.page.get_by_role("link", name=target, exact=True))
                .or_(self.page.get_by_text(target, exact=True))
            )
        )
        expect(locator.filter(visible=True), f"'{target}' should not be visible").to_have_count(0)

    def expect_element_text(self, target: str, text: str) -> None:
        expect(self.find(target, kind="any")).to_contain_text(text)

    def expect_value(self, target: str, value: str) -> None:
        expect(self.find(target, kind="field")).to_have_value(value)

    def expect_enabled(self, target: str, *, enabled: bool) -> None:
        element = self.find(target, kind="any")
        if enabled:
            expect(element).to_be_enabled()
        else:
            expect(element).to_be_disabled()

    def expect_count(self, target: str, count: int) -> None:
        mapped = self.locators.lookup(target, "web")
        if mapped is None and not is_raw_web_selector(target):
            raise ElementNotFoundError(f"counting needs a selector: add '{target}' to locators.yaml")
        expect(self.page.locator(mapped or target).filter(visible=True)).to_have_count(count)

    def expect_url(self, fragment: str) -> None:
        expect(self.page).to_have_url(re.compile(re.escape(fragment)))

    def expect_title(self, title: str, *, exact: bool) -> None:
        expect(self.page).to_have_title(title if exact else re.compile(re.escape(title)))

    def fits_screen_width(self) -> bool:
        return bool(self.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))

    # --- evidence -----------------------------------------------------------
    def screenshot(self, path: Path) -> None:
        self.page.screenshot(path=path, full_page=True)

    def source(self) -> str:
        return self.page.content()

    def location(self) -> str:
        return self.page.url


def _whole_page_intercepts(message: str) -> bool:
    """True when Playwright says the root <html> element, not an overlay, takes the pointer."""
    return any(
        "intercepts pointer events" in line and line.strip().lstrip("- ").startswith("<html")
        for line in message.splitlines()
    )
