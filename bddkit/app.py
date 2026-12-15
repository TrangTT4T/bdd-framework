"""``App``: what every step receives - the UI driver, the test data, the project, the settings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypeVar

from bddkit.drivers.base import UiDriver
from bddkit.project import Project, TestData

if TYPE_CHECKING:
    from bddkit.config import Settings
    from bddkit.network import BrowserMonitor

P = TypeVar("P")


@dataclass
class App:
    project: Project
    settings: Settings
    ui: UiDriver
    data: TestData
    page: Any = None  # Playwright Page on the web; None on mobile
    driver: Any = None  # Appium WebDriver on mobile; None on the web
    monitor: BrowserMonitor | None = None

    def on(self, page_class: type[P]) -> P:
        """A project's page object, bound to this scenario, once it is loaded:
        ``app.on(PurchasePage).buy(...)``."""
        page = page_class(self)  # type: ignore[call-arg]
        wait = getattr(page, "wait_until_loaded", None)
        if callable(wait):
            wait()
        return page

    def v(self, text: str) -> str:
        """``text`` with every ``{placeholder}`` replaced (project data, generated, remembered)."""
        return self.data.resolve(text)
