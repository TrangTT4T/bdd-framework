import re
from pathlib import Path

import pytest

from bddkit.project import MissingSecretError, ProjectError, TestData, load_project, project_names

PROJECTS = Path(__file__).resolve().parents[2] / "projects"


def write(folder: Path, text: str) -> Path:
    folder.mkdir(parents=True)
    (folder / "project.yaml").write_text(text, encoding="utf-8")
    return folder.parent


def test_environment_overrides_top_level(tmp_path: Path) -> None:
    root = write(
        tmp_path / "p", "base_url: https://prod.example.com/\nenvironments:\n  qa: {base_url: https://qa.example.com}\n"
    )
    assert load_project(root, "p").base_url == "https://prod.example.com"
    assert load_project(root, "p", "qa").base_url == "https://qa.example.com"
    with pytest.raises(ProjectError, match="no environment 'uat'"):
        load_project(root, "p", "uat")


def test_unknown_project_lists_the_known_ones(tmp_path: Path) -> None:
    root = write(tmp_path / "shop", "base_url: x\n")
    with pytest.raises(ProjectError, match="known projects: shop"):
        load_project(root, "nope")


def test_wrong_platform_is_refused(tmp_path: Path) -> None:
    root = write(tmp_path / "p", "platform: windows\n")
    with pytest.raises(ProjectError, match="platform must be one of"):
        load_project(root, "p")


def test_page_names_and_paths() -> None:
    project = load_project(PROJECTS, "local-demo")
    assert project.page_path("Login") == "/login.html"
    assert project.page_path("home") == "/"
    assert project.page_path("/other.html") == "/other.html"


def test_placeholders_secrets_and_generated_values() -> None:
    data = TestData({"Email": "a@b.c", "password": "env:PW", "greeting": "Hi {email}"}, environ={"PW": "s3"})
    assert data.resolve("{email} / {PASSWORD}") == "a@b.c / s3"
    assert data.resolve("{greeting}") == "Hi a@b.c"
    assert data.resolve("{{literal}}") == "{literal}"
    assert data.secrets() == ["s3"]
    first = data.resolve("{random email}")
    assert first == data.resolve("{random email}"), "a generated value is stable within a scenario"
    data.remember("Total", "$9")
    assert data.resolve("{total}") == "$9"


def test_missing_secret_names_the_variable() -> None:
    data = TestData({"password": "env:SHOP_PW"}, environ={})
    with pytest.raises(MissingSecretError, match="set SHOP_PW"):
        data.resolve("{password}")


def test_unknown_placeholder_is_an_error_not_a_literal() -> None:
    with pytest.raises(KeyError, match=re.escape("unknown data '{emial}'")):
        TestData({"email": "x"}, environ={}).resolve("{emial}")


def test_every_shipped_project_loads() -> None:
    names = project_names(PROJECTS)
    assert {"local-demo", "blazedemo", "shopify-demo", "settings-app"} <= set(names)
    for name in names:
        load_project(PROJECTS, name)


def test_capabilities_expand_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IOS_DEVICE_NAME", "iPhone 15")
    caps = load_project(PROJECTS, "settings-app").capabilities("ios")
    assert caps["appium:deviceName"] == "iPhone 15"
    with pytest.raises(ProjectError, match="no appium: android"):
        load_project(PROJECTS, "blazedemo").capabilities("android")
