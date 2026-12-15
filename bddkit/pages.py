"""Base page object for logic that generic steps cannot express (calculations, complex widgets).

Generic steps cover most scenarios with no code. When a project needs more, it adds
``projects/<name>/pages/*.py`` and ``projects/<name>/steps/*.py``::

    class ReservePage(WebPage):
        PATH = "/reserve.php"

        @page_action
        def choose_cheapest(self) -> PurchasePage:
            prices = [Money.parse(t) for t in self.find(self._prices).all_inner_texts()]
            ...

        # --- Locators ------------------------------------------------------
        _prices = "table.table tbody tr td:nth-child(6)"

Rules (from the ATEST03 mock project): selectors are constants at the BOTTOM of the class;
``open`` returns only when ``wait_until_loaded`` proves the page is usable; methods speak
business language and carry ``@page_action``; an action that leaves the page returns the next
page (``go_to``).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar, TypeVar

from bddkit.app import App
from bddkit.page_actions import page_action

__all__ = ["MobileScreen", "WebPage", "page_action"]
T = TypeVar("T", bound="WebPage")


class WebPage:
    PATH: ClassVar[str] = "/"

    def __init__(self, app: App) -> None:
        if app.page is None:
            raise TypeError(f"{type(self).__name__} is a web page object; this run is on {app.settings.platform}")
        self.app = app
        self.page = app.page

    def find(self, selector: str) -> Any:
        return self.page.locator(selector)

    def open(self: T) -> T:
        self.page.goto(self.PATH)
        self.wait_until_loaded()
        return self

    def wait_until_loaded(self) -> None:
        """Override: wait for the element that proves this page is ready (``app.on`` and
        ``go_to`` call it, so no step reads a page that is still being drawn)."""

    def go_to(self, target: type[T], action: Callable[[], object]) -> T:
        """Do ``action`` (a click that leaves this page), then return ``target`` once it is drawn."""
        action()
        page = target(self.app)
        page.wait_until_loaded()
        return page

    def fill_verified(self, selector: str, value: str) -> None:
        """Type ``value`` and check the field really holds it (catches dropped keystrokes)."""
        from playwright.sync_api import expect

        field = self.find(selector)
        field.fill(value)
        expect(field).to_have_value(value, timeout=2000)


class MobileScreen:
    """Screen object for native apps: use ``self.ui`` (MobileDriver) or ``self.driver`` (Appium)."""

    def __init__(self, app: App) -> None:
        if app.driver is None:
            raise TypeError(f"{type(self).__name__} is a mobile screen object; this run is on {app.settings.platform}")
        self.app = app
        self.ui = app.ui
        self.driver = app.driver
