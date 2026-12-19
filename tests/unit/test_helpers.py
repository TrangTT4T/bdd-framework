"""eventually, flaky tracking, evidence, network allow-list, traceability and the CI matrix."""

import json
import logging
from pathlib import Path

import pytest

from bddkit import matrix, traceability
from bddkit.evidence import JsonLineFormatter, redact, slug, verify_manifest, write_manifest
from bddkit.flaky import FLAKY, FlakyTracker, first_line
from bddkit.network import host_allowed
from bddkit.rules import Requirement
from bddkit.waiting import eventually


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_eventually_returns_once_the_predicate_holds() -> None:
    clock, values = FakeClock(), iter([1, 2, 3])
    assert (
        eventually(lambda: next(values), lambda v: v == 3, timeout_s=5, description="x", clock=clock, sleep=clock.sleep)
        == 3
    )


def test_eventually_fails_with_the_last_value() -> None:
    clock = FakeClock()
    with pytest.raises(AssertionError, match=r"cart count: not reached within 2 s .* last value: 0"):
        eventually(lambda: 0, lambda v: v > 0, timeout_s=2, description="cart count", clock=clock, sleep=clock.sleep)


def test_flaky_is_never_a_pass() -> None:
    tracker = FlakyTracker()
    tracker.failed_once("t1", "trace\nE   AssertionError: boom\nmore")
    assert tracker.final_outcome("t1", "passed") == FLAKY
    assert tracker.flaky == {"t1": "AssertionError: boom"}
    assert tracker.final_outcome("t2", "passed") == "passed"
    assert first_line("only line") == "only line"


def test_secrets_never_reach_logs_or_files(tmp_path: Path) -> None:
    assert redact("user s3cret and s3cret-long", ["s3cret", "s3cret-long", ""]) == "user *** and ***"
    record = logging.LogRecord("x", logging.INFO, "f", 1, "password is %s", ("s3cret",), None)
    assert json.loads(JsonLineFormatter(["s3cret"]).format(record))["message"] == "password is ***"
    assert slug("When I click / buy  now!") == "When_I_click_buy_now"


def test_manifest_detects_changes(tmp_path: Path) -> None:
    (tmp_path / "run.json").write_text("{}", encoding="utf-8")
    write_manifest(tmp_path)
    assert verify_manifest(tmp_path) == []
    (tmp_path / "run.json").write_text('{"changed": 1}', encoding="utf-8")
    assert verify_manifest(tmp_path) == ["changed: run.json"]


@pytest.mark.parametrize(
    ("url", "allowed", "ok"),
    [
        ("https://blazedemo.com/x", ["blazedemo.com"], True),
        ("https://www.blazedemo.com/x", ["blazedemo.com"], True),
        ("https://evilblazedemo.com/x", ["blazedemo.com"], False),
        ("https://tracker.io/p.js", ["blazedemo.com"], False),
        ("http://127.0.0.1:5000/a", ["blazedemo.com"], True),
        ("data:image/png;base64,xx", ["blazedemo.com"], True),
        ("https://anything.io", [], True),
    ],
)
def test_host_allow_list(url: str, allowed: list[str], ok: bool) -> None:
    assert host_allowed(url, allowed) is ok


def test_traceability_worst_outcome_decides() -> None:
    registry = {
        "REQ-1": Requirement("REQ-1", "login", "high"),
        "REQ-2": Requirement("REQ-2", "cart", "high"),
        "REQ-3": Requirement("REQ-3", "search", "low"),
    }
    results = [
        traceability.Result("a", "ok", frozenset({"REQ-1"}), "passed"),
        traceability.Result("b", "flaky one", frozenset({"REQ-1"}), "flaky"),
        traceability.Result("c", "bug", frozenset({"REQ-2"}), "known-defect"),
        traceability.Result("d", "loose", frozenset(), "passed"),
    ]
    built = traceability.build(registry, results)
    assert [r["status"] for r in built["requirements"]] == ["FLAKY", "KNOWN DEFECT", "NOT COVERED"]
    assert built["untraced"] == [{"name": "loose", "outcome": "passed"}]
    assert "| REQ-1 login | high |" in traceability.to_markdown("t", built)


def test_matrix_fails_on_failures_and_on_runs_that_ran_nothing(tmp_path: Path) -> None:
    def run(label: str, status: str, counts: dict[str, int]) -> Path:
        folder = tmp_path / label
        folder.mkdir()
        data = {
            "label": label,
            "project": "p",
            "counts": counts,
            "requirements": [{"id": "REQ-1", "title": "t", "status": status}],
        }
        (folder / "traceability.json").write_text(json.dumps(data), encoding="utf-8")
        return folder / "traceability.json"

    good = run("p-chromium", "PASS", {"passed": 3})
    text, ok = matrix.merge([good])
    assert ok
    assert "| p REQ-1 t | 🟢 **PASS** |" in text
    assert "🟢 **OK**" in text
    _, ok = matrix.merge([good, run("p-firefox", "FAIL", {"failed": 1})])
    assert not ok
    _, ok = matrix.merge([good, run("p-webkit", "SKIPPED", {"skipped": 3})])
    assert not ok, "a run where everything was skipped is not a pass"


def test_only_the_root_element_counts_as_a_webkit_hit_test_glitch() -> None:
    from bddkit.drivers.web import _whole_page_intercepts

    glitch = '  - performing tap action\n    - <html lang="en">…</html> intercepts pointer events\n'
    overlay = '  - performing tap action\n    - <div class="cookie-banner">…</div> intercepts pointer events\n'
    assert _whole_page_intercepts(glitch)
    assert not _whole_page_intercepts(overlay)
    assert not _whole_page_intercepts("Timeout 3000ms exceeded")


def test_a_not_browser_tag_skips_only_on_that_browser(tmp_path: Path) -> None:
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[2]
    project = tmp_path / "p"
    (project / "features").mkdir(parents=True)
    (project / "project.yaml").write_text("base_url: https://example.invalid\ntag_rules: off\n", encoding="utf-8")
    (project / "features" / "x.feature").write_text(
        "Feature: f\n  @not-webkit\n  Scenario: s\n    Given I open the home page\n", encoding="utf-8"
    )

    def run(*args: str) -> str:
        result = subprocess.run(  # noqa: S603 - our own interpreter
            [
                sys.executable,
                "-m",
                "pytest",
                "tests/test_scenarios.py",
                "--project",
                "p",
                "-o",
                f"projects_dir={tmp_path}",
                "-q",
                "-p",
                "no:cacheprovider",
                "--reruns",
                "0",
                "-rs",
                *args,
            ],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        return result.stdout + result.stderr

    # The skip happens before any browser starts, so no WebKit is needed to check it.
    assert "1 skipped" in run("--browser", "webkit")
    assert "@not-webkit: known tool limitation" in run("--browser", "webkit")
    assert "1 test collected" in run("--browser", "firefox", "--co")


def test_tag_rules_off_in_yaml_is_understood(tmp_path: Path) -> None:
    from bddkit.project import load_project

    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "project.yaml").write_text("base_url: x\ntag_rules: off\n", encoding="utf-8")
    assert load_project(tmp_path, "p").tag_rules == "off"


def test_reports_are_coloured() -> None:
    registry = {"REQ-1": Requirement("REQ-1", "login", "high"), "REQ-2": Requirement("REQ-2", "cart", "high")}
    results = [
        traceability.Result("a", "ok", frozenset({"REQ-1"}), "passed"),
        traceability.Result("b", "<bad> & broken", frozenset({"REQ-2"}), "failed"),
    ]
    built = traceability.build(registry, results)
    markdown = traceability.to_markdown("t", built)
    assert "| 🟢 **PASS** |" in markdown
    assert "| 🔴 **FAIL** |" in markdown
    assert "🔴 failed <bad> & broken" in markdown
    html = traceability.to_html("t", built)
    assert 'style="background:#dafbe1;color:#116329">PASS</td>' in html
    assert 'style="background:#ffebe9;color:#a40e26">FAIL</td>' in html
    assert "&lt;bad&gt; &amp; broken" in html, "scenario names are escaped"


def test_matrix_html(tmp_path: Path) -> None:
    folder = tmp_path / "p-chromium"
    folder.mkdir()
    data = {
        "label": "p-chromium",
        "project": "p",
        "counts": {"failed": 1},
        "requirements": [{"id": "REQ-1", "title": "t", "status": "FAIL"}],
    }
    (folder / "traceability.json").write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "quality-matrix.html"
    assert matrix.main([str(folder / "traceability.json"), "--html", str(out)]) == 1
    assert "background:#ffebe9" in out.read_text(encoding="utf-8")
