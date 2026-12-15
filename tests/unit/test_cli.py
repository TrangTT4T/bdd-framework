import subprocess
import sys
from pathlib import Path

import pytest

from bddkit.__main__ import main, new_project
from bddkit.project import load_project

ROOT = Path(__file__).resolve().parents[2]


def test_new_web_project_loads_and_its_scenarios_collect(tmp_path: Path) -> None:
    folder = new_project(tmp_path, "my-shop", "https://www.shop.example.com/", "web")
    project = load_project(tmp_path, "my-shop")
    assert project.base_url == "https://www.shop.example.com"
    assert project.allowed_hosts == ("shop.example.com",)
    assert "@REQ-MYSHOP-01" in (folder / "features" / "smoke.feature").read_text(encoding="utf-8")
    result = subprocess.run(  # noqa: S603 - our own interpreter
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_scenarios.py",
            "--project",
            "my-shop",
            "--collect-only",
            "-q",
            "--fail-on-uncovered",
            "-p",
            "no:cacheprovider",
            "-o",
            f"projects_dir={tmp_path}",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]


def test_new_app_project(tmp_path: Path) -> None:
    new_project(tmp_path, "my-app", "", "android")
    assert load_project(tmp_path, "my-app").platform == "android"


@pytest.mark.parametrize(
    ("name", "url", "message"), [("My Shop", "https://x.io", "lower case"), ("shop", "x.io", "must start with http")]
)
def test_bad_input_is_refused(tmp_path: Path, name: str, url: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        new_project(tmp_path, name, url, "web")


def test_list(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--projects-dir", str(ROOT / "projects"), "list"]) == 0
    assert "blazedemo" in capsys.readouterr().out
