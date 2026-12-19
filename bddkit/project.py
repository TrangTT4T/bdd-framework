"""One project = one website or app: ``projects/<name>/project.yaml`` and its folders.

    name: BlazeDemo                 # display name
    platform: web                   # default platform: web | android | ios
    base_url: https://blazedemo.com
    environments:                   # --env staging -> these values override the top level
      staging: {base_url: https://staging.example.com}
    serve: site                     # optional: serve this folder locally (offline demo sites)
    timeout_ms: 10000
    network:
      allow: [blazedemo.com]        # web: block every other host (ads, trackers); omit = allow all
    pages:                          # names for 'Given I open the "login" page'
      login: /login
    data:                           # values for {placeholders} in steps
      valid email: tester@example.com
      valid password: env:SHOP_PASSWORD     # secrets come from the environment / .env only
    known_defects:                  # @defect-<ID> -> strict expected failure
      BUG-12: Search ignores upper case
    tag_rules: strict               # strict: @REQ/@risk/@smoke|@regression rules; off: none
    ci:
      targets: [chromium, Pixel 7]  # what CI runs by default for this project
    appium:                         # native mobile (platform android / ios)
      server: http://127.0.0.1:4723
      android: {platformName: Android, appium:automationName: UiAutomator2, ...}
      ios: {platformName: iOS, appium:automationName: XCUITest, ...}

Pure logic: no pytest, no browser. Unit-tested in tests/unit/test_project.py.
"""

from __future__ import annotations

import os
import random
import re
import string
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

PLATFORMS = ("web", "android", "ios")
ENV_PREFIX = "env:"
_PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


class ProjectError(ValueError):
    """project.yaml (or a file it points to) is wrong; the message says how to fix it."""


class MissingSecretError(LookupError):
    """A data value is ``env:NAME`` and NAME is not set."""

    def __init__(self, variable: str, key: str) -> None:
        super().__init__(f"set {variable} (used by data '{key}') in .env or the CI secrets")
        self.variable = variable


@dataclass(frozen=True)
class Project:
    name: str
    folder: Path
    title: str
    platform: str
    base_url: str
    serve: Path | None
    timeout_ms: int
    allowed_hosts: tuple[str, ...]
    pages: Mapping[str, str]
    data: Mapping[str, str]
    known_defects: Mapping[str, str]
    tag_rules: str
    ci_targets: tuple[str, ...]
    appium: Mapping[str, Any] = field(default_factory=dict)

    @property
    def features_dir(self) -> Path:
        return self.folder / "features"

    @property
    def locators_file(self) -> Path:
        return self.folder / "locators.yaml"

    @property
    def requirements_file(self) -> Path:
        return self.folder / "requirements.toml"

    def page_path(self, name: str) -> str:
        """A page name from ``pages:`` ("login"), else the text itself (a path or a URL)."""
        key = name.strip().lower()
        for page, path in self.pages.items():
            if page.lower() == key:
                return path
        if key in {"home", "start"}:
            return "/"
        return name

    def capabilities(self, platform: str) -> dict[str, Any]:
        caps = self.appium.get(platform)
        if not isinstance(caps, dict) or not caps:
            raise ProjectError(f"{self.name}: project.yaml has no appium: {platform}: capabilities")
        return {str(k): _expand_env(v) for k, v in caps.items()}

    @property
    def appium_server(self) -> str:
        return str(self.appium.get("server", "http://127.0.0.1:4723"))


def project_names(projects_dir: Path) -> list[str]:
    return sorted(p.parent.name for p in projects_dir.glob("*/project.yaml"))


def load_project(projects_dir: Path, name: str, env: str = "") -> Project:
    folder = projects_dir / name
    file = folder / "project.yaml"
    if not file.is_file():
        known = ", ".join(project_names(projects_dir)) or "none"
        raise ProjectError(f"no project '{name}' (no {file}); known projects: {known}")
    raw = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ProjectError(f"{file}: must be a mapping")
    if env:
        environments = raw.get("environments") or {}
        if env not in environments:
            raise ProjectError(f"{name}: no environment '{env}' (has: {', '.join(environments) or 'none'})")
        raw = {**raw, **(environments[env] or {})}
    platform = str(raw.get("platform", "web"))
    if platform not in PLATFORMS:
        raise ProjectError(f"{name}: platform must be one of {PLATFORMS}, got {platform!r}")
    serve = raw.get("serve")
    serve_dir = (folder / str(serve)).resolve() if serve else None
    if serve_dir is not None and not serve_dir.is_dir():
        raise ProjectError(f"{name}: serve folder {serve_dir} does not exist")
    tag_rules = raw.get("tag_rules", "strict")
    if isinstance(tag_rules, bool):  # YAML reads a bare off / on as False / True
        tag_rules = "strict" if tag_rules else "off"
    tag_rules = str(tag_rules)
    if tag_rules not in {"strict", "off"}:
        raise ProjectError(f"{name}: tag_rules is 'strict' or 'off', got {tag_rules!r}")
    data = {str(k): "" if v is None else str(v) for k, v in (raw.get("data") or {}).items()}
    return Project(
        name=name,
        folder=folder,
        title=str(raw.get("name", name)),
        platform=platform,
        base_url=str(raw.get("base_url", "")).rstrip("/"),
        serve=serve_dir,
        timeout_ms=int(raw.get("timeout_ms", 10000)),
        allowed_hosts=tuple(str(h).lower() for h in (raw.get("network") or {}).get("allow", []) or []),
        pages={str(k): str(v) for k, v in (raw.get("pages") or {}).items()},
        data=data,
        known_defects={str(k): str(v) for k, v in (raw.get("known_defects") or {}).items()},
        tag_rules=tag_rules,
        ci_targets=tuple(str(t) for t in (raw.get("ci") or {}).get("targets", []) or []),
        appium=dict(raw.get("appium") or {}),
    )


def _expand_env(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(ENV_PREFIX):
        return os.environ.get(value.removeprefix(ENV_PREFIX), "")
    return value


class TestData:
    """Values for ``{placeholders}`` in steps: project data, generated values, remembered values.

    One instance per scenario: ``remember`` (from 'I remember the text of "Total" as "total"')
    never leaks into another scenario.
    """

    __test__ = False  # not a pytest test class

    def __init__(self, data: Mapping[str, str], environ: Mapping[str, str] | None = None) -> None:
        self._data = {k.lower(): v for k, v in data.items()}
        self._environ = os.environ if environ is None else environ
        self._remembered: dict[str, str] = {}
        self._generated: dict[str, str] = {}

    def remember(self, name: str, value: str) -> None:
        self._remembered[name.strip().lower()] = value

    def value(self, key: str) -> str:
        name = key.strip().lower()
        if name in self._remembered:
            return self._remembered[name]
        if name in self._data:
            raw = self._data[name]
            if raw.startswith(ENV_PREFIX):
                variable = raw.removeprefix(ENV_PREFIX)
                if not self._environ.get(variable):
                    raise MissingSecretError(variable, key)
                return self._environ[variable]
            return self.resolve(raw)
        generated = self._generate(name)
        if generated is not None:
            return generated
        known = sorted(set(self._data) | set(self._remembered))
        raise KeyError(f"unknown data '{{{key}}}': add it under data: in project.yaml (known: {known})")

    def resolve(self, text: str) -> str:
        """Replace every ``{key}`` in ``text``. ``{{`` / ``}}`` are kept as literal braces."""
        if "{" not in text:
            return text
        escaped = text.replace("{{", "\0").replace("}}", "\1")
        resolved = _PLACEHOLDER.sub(lambda m: self.value(m.group(1)), escaped)
        return resolved.replace("\0", "{").replace("\1", "}")

    def secrets(self) -> list[str]:
        """Every secret value in use: masked in logs, evidence and reports."""
        found = []
        for raw in self._data.values():
            if raw.startswith(ENV_PREFIX):
                value = self._environ.get(raw.removeprefix(ENV_PREFIX), "")
                if value:
                    found.append(value)
        return found

    def _generate(self, name: str) -> str | None:
        """Built-in values; one value per name per scenario, so a step can reuse it."""
        makers = {
            "random email": lambda: f"qa+{_token()}@example.com",
            "random name": lambda: "QA " + _token().capitalize(),
            "random number": lambda: str(random.randint(100000, 999999)),  # noqa: S311 - test data
            "timestamp": lambda: str(int(time.time())),
            "today": lambda: datetime.now(tz=UTC).date().isoformat(),
        }
        if name not in makers:
            return None
        if name not in self._generated:
            self._generated[name] = makers[name]()
        return self._generated[name]


def _token() -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=8))  # noqa: S311
