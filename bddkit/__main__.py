"""Command line: start a new project for a website or an app.

python -m bddkit new my-shop --url https://shop.example.com
python -m bddkit new my-app --platform android
python -m bddkit list
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from bddkit.project import load_project, project_names

WEB_PROJECT = """\
# {title}: everything about this website. The framework code is shared by every project.
name: {title}
platform: web
base_url: {url}
environments:              # --env staging (or BDD_ENV=staging): same scenarios, other deployment
  staging:
    base_url: {url}
timeout_ms: 10000
network:
  allow: [{host}]          # block every other host (ads, trackers); [] = allow all
pages:                     # names for: Given I open the "login" page
  login: /login
data:                      # values for {{placeholders}} in steps
  valid email: tester@example.com
  valid password: env:{env_prefix}_PASSWORD   # secrets: .env locally, BDD_ENV_FILE secret in CI
known_defects: {{}}          # BUG-1: what is wrong  ->  tag the scenario @defect-BUG-1
tag_rules: strict          # strict: every scenario needs @REQ-..., one @risk-*, @smoke or @regression
ci:
  targets: [chromium, Pixel 7]    # chromium firefox webkit "Pixel 7" "iPhone 15"
"""

APP_PROJECT = """\
# {title}: a native app driven by Appium. The framework code is shared by every project.
name: {title}
platform: {platform}
timeout_ms: 15000
appium:
  server: http://127.0.0.1:4723
  android:
    platformName: Android
    appium:automationName: UiAutomator2
    appium:app: env:ANDROID_APP          # path or URL of the .apk (or appPackage + appActivity)
  ios:
    platformName: iOS
    appium:automationName: XCUITest
    appium:app: env:IOS_APP              # path of the .app / .ipa (or bundleId)
    appium:deviceName: env:IOS_DEVICE_NAME
data:
  valid password: env:{env_prefix}_PASSWORD
tag_rules: strict
ci:
  targets: [{platform}]
"""

LOCATORS = """\
# Only the element names the framework cannot guess. Everything else is found like a user finds
# it: by button/link text, field label or placeholder (web), accessibility id or text (mobile).
#
# Search box: "input[name=q]"            # a string: the web selector
# Login:
#   web: "[data-test=login]"
#   android: "accessibility id=login"
#   ios: "accessibility id=login"
"""

REQUIREMENTS = """\
# Requirement registry: every scenario names a requirement; every requirement needs a scenario.
# risk = likelihood x impact, banded: low | medium | high

[REQ-{code}-01]
title = "The start {where} opens"
risk = "high"
"""

FEATURE = """\
{platform_tag}Feature: Smoke
  The first scenario of a new project. Generic steps: see docs/STEPS.md.

  @smoke @risk-high @REQ-{code}-01
  Scenario: The start {where} opens
    Given I open the home {where}
    {check}
"""


def new_project(projects_dir: Path, name: str, url: str, platform: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise ValueError("a project name is lower case letters, digits and hyphens, e.g. my-shop")
    folder = projects_dir / name
    if folder.exists():
        raise ValueError(f"{folder} already exists")
    title = name.replace("-", " ").title()
    code = re.sub(r"[^A-Z0-9]", "", name.upper())[:8] or "APP"
    env_prefix = re.sub(r"[^A-Z0-9]", "_", name.upper())
    (folder / "features").mkdir(parents=True)
    if platform == "web":
        if not url.startswith(("http://", "https://")):
            raise ValueError("--url must start with http:// or https://")
        host = re.sub(r"^https?://", "", url).split("/")[0].split(":")[0].removeprefix("www.")
        text = WEB_PROJECT.format(title=title, url=url.rstrip("/"), host=host, env_prefix=env_prefix)
        where, check, platform_tag = "page", f'Then the URL should contain "{host}"', "@web\n"
    else:
        text = APP_PROJECT.format(title=title, platform=platform, env_prefix=env_prefix)
        # A placeholder: replace "Welcome" with a text the app's first screen really shows.
        where, check, platform_tag = "screen", 'Then I should see "Welcome"', "@mobile-app\n"
    (folder / "project.yaml").write_text(text, encoding="utf-8")
    (folder / "locators.yaml").write_text(LOCATORS, encoding="utf-8")
    (folder / "requirements.toml").write_text(REQUIREMENTS.format(code=code, where=where), encoding="utf-8")
    feature = FEATURE.format(code=code, where=where, check=check, platform_tag=platform_tag)
    (folder / "features" / "smoke.feature").write_text(feature, encoding="utf-8")
    load_project(projects_dir, name)  # what we wrote must load
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m bddkit", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--projects-dir", default="projects")
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="create projects/NAME from a template")
    new.add_argument("name")
    new.add_argument("--url", default="", help="the website's address (web projects)")
    new.add_argument("--platform", default="web", choices=["web", "android", "ios"])
    commands.add_parser("list", help="list the projects")
    args = parser.parse_args(argv)
    projects_dir = Path(args.projects_dir)
    if args.command == "list":
        for name in project_names(projects_dir):
            project = load_project(projects_dir, name)
            sys.stdout.write(f"{name:20} {project.platform:8} {project.base_url or project.title}\n")
        return 0
    try:
        folder = new_project(projects_dir, args.name, args.url, args.platform)
    except ValueError as error:
        sys.stderr.write(f"error: {error}\n")
        return 2
    sys.stdout.write(
        f"created {folder}/\n"
        f"  1. write scenarios in {folder}/features/*.feature (steps: docs/STEPS.md)\n"
        f"  2. pytest --project {args.name}" + (" --platform " + args.platform if args.platform != "web" else "") + "\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
