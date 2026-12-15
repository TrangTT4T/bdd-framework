"""The contract between generic steps and a platform. Steps never touch Playwright or Appium.

``target`` is what the Gherkin step names: an element name ("Login"), resolved through
locators.yaml or found the way a user would, or a raw selector. ``nth`` is 1-based
("the 2nd "Choose This Flight"").
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class NotSupportedError(NotImplementedError):
    def __init__(self, action: str, platform: str) -> None:
        super().__init__(f"'{action}' is not available on {platform}; tag the scenario @web or write a custom step")


class UiDriver(ABC):
    platform: str = "?"

    # --- navigation -------------------------------------------------------
    @abstractmethod
    def open(self, path_or_url: str) -> None: ...

    def back(self) -> None:
        raise NotSupportedError("go back", self.platform)

    def reload(self) -> None:
        raise NotSupportedError("reload", self.platform)

    # --- actions ----------------------------------------------------------
    @abstractmethod
    def click(self, target: str, nth: int = 1) -> None: ...

    def tap(self, target: str, nth: int = 1) -> None:
        self.click(target, nth)

    @abstractmethod
    def fill(self, target: str, value: str) -> None: ...

    @abstractmethod
    def clear(self, target: str) -> None: ...

    def select(self, target: str, option: str) -> None:
        raise NotSupportedError("select", self.platform)

    def set_field(self, target: str, value: str) -> None:
        """Fill a text field or choose an option, whichever ``target`` is (form tables)."""
        self.fill(target, value)

    def set_checked(self, target: str, *, checked: bool) -> None:
        raise NotSupportedError("check", self.platform)

    def press_key(self, key: str) -> None:
        raise NotSupportedError("press a key", self.platform)

    def hover(self, target: str) -> None:
        raise NotSupportedError("hover", self.platform)

    def scroll_to(self, target: str) -> None:
        raise NotSupportedError("scroll", self.platform)

    # --- reading and checking ---------------------------------------------
    @abstractmethod
    def text_of(self, target: str, nth: int = 1) -> str: ...

    @abstractmethod
    def expect_text(self, text: str, *, visible: bool = True) -> None: ...

    @abstractmethod
    def expect_element(self, target: str, *, visible: bool = True) -> None: ...

    @abstractmethod
    def expect_element_text(self, target: str, text: str) -> None: ...

    def expect_value(self, target: str, value: str) -> None:
        raise NotSupportedError("read a field value", self.platform)

    def expect_enabled(self, target: str, *, enabled: bool) -> None:
        raise NotSupportedError("check enabled", self.platform)

    @abstractmethod
    def expect_count(self, target: str, count: int) -> None: ...

    def expect_url(self, fragment: str) -> None:
        raise NotSupportedError("check the URL", self.platform)

    def expect_title(self, title: str, *, exact: bool) -> None:
        raise NotSupportedError("check the page title", self.platform)

    def fits_screen_width(self) -> bool:
        raise NotSupportedError("check the screen width", self.platform)

    # --- evidence ---------------------------------------------------------
    @abstractmethod
    def screenshot(self, path: Path) -> None: ...

    @abstractmethod
    def source(self) -> str: ...

    @abstractmethod
    def location(self) -> str: ...
