"""Element names in Gherkin -> selectors, per platform.

``projects/<name>/locators.yaml``::

    Departure city: "select[name=fromPort]"          # a string: the web selector
    Login:
      web: "[data-test=login-button]"
      android: "accessibility id=test-LOGIN"
      ios: "accessibility id=test-LOGIN"
      mobile: "accessibility id=test-LOGIN"          # android and ios share it

A name missing from the file is not an error: the drivers then look for it the way a user
would (button/link text, field label, placeholder ... on the web; accessibility id and visible
text on mobile). Add a name to the file only when that guess is wrong or ambiguous.

A step may also hold a raw selector: ``css=...``, ``xpath=...``, ``//...``, ``#id``, ``[attr]``
on the web; ``accessibility id=...``, ``id=...``, ``xpath=...``, ``-android uiautomator=...`` on mobile.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml

WEB_RAW_PREFIXES = (
    "css=",
    "xpath=",
    "text=",
    "id=",
    "role=",
    "data-testid=",
    "internal:",
    "nth=",
    "//",
    "#",
    "[",
)
MOBILE_STRATEGIES = {
    "accessibility id": "accessibility id",
    "id": "id",
    "xpath": "xpath",
    "class name": "class name",
    "-android uiautomator": "-android uiautomator",
    "-ios predicate string": "-ios predicate string",
    "-ios class chain": "-ios class chain",
}
PLATFORM_KEYS = ("web", "android", "ios", "mobile")


class LocatorError(ValueError):
    pass


def is_raw_web_selector(target: str) -> bool:
    return target.startswith(WEB_RAW_PREFIXES)


def parse_mobile_selector(target: str) -> tuple[str, str] | None:
    """``accessibility id=Login`` -> ("accessibility id", "Login"); ``//x`` -> xpath; else None."""
    if target.startswith("//") or target.startswith("(//"):
        return "xpath", target
    head, sep, tail = target.partition("=")
    if sep and head.strip().lower() in MOBILE_STRATEGIES:
        return MOBILE_STRATEGIES[head.strip().lower()], tail
    return None


@dataclass(frozen=True)
class LocatorMap:
    entries: Mapping[str, Mapping[str, str]]

    @classmethod
    def empty(cls) -> LocatorMap:
        return cls({})

    @classmethod
    def load(cls, path: Path) -> LocatorMap:
        if not path.is_file():
            return cls.empty()
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise LocatorError(f"{path}: must map element names to selectors")
        return cls.from_mapping(raw, source=str(path))

    @classmethod
    def from_mapping(cls, raw: Mapping[str, object], source: str = "locators") -> LocatorMap:
        entries: dict[str, dict[str, str]] = {}
        for name, value in raw.items():
            if isinstance(value, str):
                entries[str(name).strip().lower()] = {"web": value}
            elif isinstance(value, dict):
                unknown = set(map(str, value)) - set(PLATFORM_KEYS)
                if unknown:
                    raise LocatorError(f"{source}: '{name}' has unknown keys {sorted(unknown)}; use {PLATFORM_KEYS}")
                entries[str(name).strip().lower()] = {str(k): str(v) for k, v in value.items()}
            else:
                raise LocatorError(f"{source}: '{name}' must be a selector or a mapping of platforms")
        return cls(entries)

    def lookup(self, name: str, platform: str) -> str | None:
        entry = self.entries.get(name.strip().lower())
        if entry is None:
            return None
        if platform in entry:
            return entry[platform]
        if platform in {"android", "ios"}:
            return entry.get("mobile")
        return None

    def names(self) -> list[str]:
        return sorted(self.entries)
