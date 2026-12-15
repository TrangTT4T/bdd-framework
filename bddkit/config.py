"""Run settings: command-line option > environment variable > project.yaml > default.

Secrets never come from the command line (shell history, CI logs): only from the environment,
with ``.env`` (git-ignored) loaded first for local runs.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from bddkit.project import PLATFORMS, Project, load_project


def add_options(parser: pytest.Parser) -> None:
    group = parser.getgroup("bddkit", "bddkit: generic BDD framework")
    group.addoption(
        "--project",
        default=os.getenv("BDD_PROJECT", ""),
        help="project (folder under projects/) to test (env BDD_PROJECT)",
    )
    group.addoption(
        "--env",
        dest="bdd_env",
        default=os.getenv("BDD_ENV", ""),
        help="environment from project.yaml 'environments:' (env BDD_ENV)",
    )
    group.addoption(
        "--platform",
        default=os.getenv("BDD_PLATFORM", ""),
        choices=["", *PLATFORMS],
        help="web (Playwright) | android | ios (Appium); default: the project's (env BDD_PLATFORM)",
    )
    group.addoption(
        "--ui-timeout",
        type=int,
        default=int(os.getenv("BDD_UI_TIMEOUT_MS", "0")),
        help="action/assertion timeout in ms; default: the project's timeout_ms (env BDD_UI_TIMEOUT_MS)",
    )
    group.addoption(
        "--appium-server",
        default=os.getenv("APPIUM_SERVER", ""),
        help="Appium server URL; default: the project's appium.server (env APPIUM_SERVER)",
    )
    group.addoption(
        "--fail-on-uncovered",
        action="store_true",
        default=False,
        help="fail when a requirement in requirements.toml has no scenario",
    )
    parser.addini("projects_dir", "folder holding one sub-folder per project", default="projects")
    parser.addini("default_project", "project used when --project/BDD_PROJECT is not given", default="")


@dataclass(frozen=True)
class Settings:
    project: Project
    platform: str
    base_url: str
    timeout_ms: int
    env: str = ""
    browser: str = "chromium"
    device: str = ""
    appium_server: str = ""

    @classmethod
    def from_pytest(cls, config: pytest.Config, base_url_override: str = "") -> Settings:
        root = Path(config.rootpath)
        name = str(config.getoption("project") or config.getini("default_project") or "")
        if not name:
            raise pytest.UsageError("choose a project: --project NAME or BDD_PROJECT=NAME (folders in projects/)")
        env = str(config.getoption("bdd_env") or "")
        try:
            project = load_project(root / str(config.getini("projects_dir")), name, env)
        except ValueError as error:
            raise pytest.UsageError(str(error)) from None
        platform = str(config.getoption("platform") or project.platform)
        base_url = (
            base_url_override
            or str(config.getoption("base_url", default=None) or "")
            or os.getenv("BDD_BASE_URL", "")
            or project.base_url
        )
        if platform == "web" and not base_url and project.serve is None:
            raise pytest.UsageError(f"{name}: no base_url (project.yaml, --base-url or BDD_BASE_URL)")
        timeout = int(config.getoption("ui_timeout") or project.timeout_ms)
        if timeout < 1000:
            raise pytest.UsageError(f"--ui-timeout is in milliseconds; {timeout} is too small to be meant")
        browsers = config.getoption("browser", default=None) or ["chromium"]
        return cls(
            project=project,
            platform=platform,
            base_url=base_url.rstrip("/"),
            timeout_ms=timeout,
            env=env,
            browser=str(browsers[0]),
            device=str(config.getoption("device", default=None) or ""),
            appium_server=str(config.getoption("appium_server") or project.appium_server),
        )

    @property
    def target(self) -> str:
        if self.platform != "web":
            return self.platform
        return self.device.replace(" ", "-") if self.device else self.browser

    @property
    def label(self) -> str:
        """Short run name for reports and CI artifacts: ``blazedemo-Pixel-7``."""
        return f"{self.project.name}-{self.target}" + (f"-{self.env}" if self.env else "")

    def public(self) -> dict[str, Any]:
        return {
            "project": self.project.name,
            "env": self.env or None,
            "platform": self.platform,
            "base_url": self.base_url if self.platform == "web" else None,
            "browser": self.browser if self.platform == "web" else None,
            "device": self.device or None,
            "timeout_ms": self.timeout_ms,
        }
