"""bddkit.issues: one issue per failing scenario, updated - never duplicated - on later runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bddkit import issues, matrix, traceability
from bddkit.issues import Context, apply, collect, passed_targets, plan

CTX1 = Context("o/r", "101", "https://github.com/o/r/actions/runs/101", "abc1234", "main")
CTX2 = Context("o/r", "102", "https://github.com/o/r/actions/runs/102", "def5678", "main")
TAGS = ["REQ-SEARCH-1", "risk-high", "smoke", "web"]


def result(name: str, outcome: str, message: str = "", step: str = "") -> dict[str, Any]:
    return {
        "nodeid": f"tests/test_scenarios.py::{name}",
        "feature": "Search",
        "name": name,
        "tags": TAGS,
        "outcome": outcome,
        "message": message,
        "step": step,
        "evidence": "evidence/x" if outcome == "failed" else "",
        "duration": 1.0,
    }


def run(label: str, *results: dict[str, Any], project: str = "shop") -> dict[str, Any]:
    return {"label": label, "project": project, "results": list(results)}


class FakeGitHub:
    """In-memory issues: just enough of the REST API."""

    def __init__(self) -> None:
        self.store: dict[int, dict[str, Any]] = {}
        self.comments: dict[int, list[str]] = {}
        self.labels: set[str] = set()

    def issues(self, label: str) -> list[dict[str, Any]]:
        return [dict(i) for i in self.store.values() if label in i["labels"]]

    def ensure_label(self, name: str, colour: str) -> None:
        self.labels.add(name)

    def create(self, title: str, body: str, labels: list[str]) -> dict[str, Any]:
        number = len(self.store) + 1
        self.store[number] = {
            "number": number,
            "title": title,
            "body": body,
            "labels": labels,
            "state": "open",
            "state_reason": None,
            "html_url": f"https://github.com/o/r/issues/{number}",
        }
        return self.store[number]

    def edit(self, number: int, **fields: Any) -> dict[str, Any]:
        self.store[number].update(fields)
        return self.store[number]

    def comment(self, number: int, body: str) -> None:
        self.comments.setdefault(number, []).append(body)


def sync(gh: FakeGitHub, runs: list[dict[str, Any]], ctx: Context, **kw: Any) -> list[issues.Action]:
    return apply(gh, plan(collect(runs), gh.issues(issues.LABEL), passed_targets(runs), ctx, **kw))


TIMEOUT = "Timeout 10012ms exceeded waiting for 'Search'"


def test_a_failure_opens_one_issue_and_later_runs_update_it() -> None:
    gh = FakeGitHub()
    failing = [run("shop-chromium", result("Find a product", "failed", TIMEOUT, "When I tap Search"))]
    actions = sync(gh, failing, CTX1)
    assert [a.kind for a in actions] == ["create"]
    issue = gh.store[1]
    assert issue["title"] == "[bdd] shop: Find a product fails"
    assert issue["labels"] == ["bdd-failure", "project:shop"]
    assert "When I tap Search" in issue["body"]
    assert "REQ-SEARCH-1" in issue["body"]
    assert "seen in **1** run(s)" in issue["body"]

    same_again = [
        run("shop-chromium", result("Find a product", "failed", TIMEOUT.replace("10012", "10034"), "When I tap Search"))
    ]
    actions = sync(gh, same_again, CTX2)
    assert [a.kind for a in actions] == ["update"]
    assert len(gh.store) == 1, "no duplicate"
    assert "seen in **2** run(s)" in gh.store[1]["body"]
    assert 1 not in gh.comments, "the same failure again: no comment noise"


def test_a_rerun_of_the_same_workflow_run_does_not_count_twice() -> None:
    gh = FakeGitHub()
    failing = [run("shop-chromium", result("Find a product", "failed", TIMEOUT))]
    sync(gh, failing, CTX1)
    sync(gh, failing, CTX1)
    assert len(gh.store) == 1
    assert "seen in **1** run(s)" in gh.store[1]["body"]


def test_a_new_error_or_target_adds_a_comment() -> None:
    gh = FakeGitHub()
    sync(gh, [run("shop-chromium", result("Find a product", "failed", TIMEOUT))], CTX1)
    sync(gh, [run("shop-webkit", result("Find a product", "failed", "Element not found: Search"))], CTX2)
    assert len(gh.store) == 1
    assert "A new failure" in gh.comments[1][0]
    assert "shop-webkit" in gh.comments[1][0]


def test_outline_rows_and_targets_share_one_issue() -> None:
    gh = FakeGitHub()
    runs = [
        run("shop-chromium", result("Book [Paris-Rome]", "failed", "x"), result("Book [Oslo-Rome]", "failed", "y")),
        run("shop-firefox", result("Book [Paris-Rome]", "failed", "x")),
    ]
    actions = sync(gh, runs, CTX1)
    assert [a.kind for a in actions] == ["create"]
    body = gh.store[1]["body"]
    assert "shop-chromium [Paris-Rome]" in body
    assert "shop-chromium [Oslo-Rome]" in body
    assert "shop-firefox" in body


def test_same_scenario_in_two_projects_gets_two_issues() -> None:
    gh = FakeGitHub()
    runs = [
        run("a-chromium", result("Login", "failed"), project="a"),
        run("b-chromium", result("Login", "failed"), project="b"),
    ]
    assert [a.kind for a in sync(gh, runs, CTX1)] == ["create", "create"]


def test_closed_issue_is_reopened_but_not_planned_is_respected() -> None:
    gh = FakeGitHub()
    failing = [run("shop-chromium", result("Find a product", "failed", TIMEOUT))]
    sync(gh, failing, CTX1)
    gh.store[1].update(state="closed", state_reason="completed")
    assert [a.kind for a in sync(gh, failing, CTX2)] == ["reopen"]
    assert gh.store[1]["state"] == "open"
    assert "Failing again" in gh.comments[1][-1]

    gh.store[1].update(state="closed", state_reason="not_planned")
    ctx3 = Context("o/r", "103", "u", "", "main")
    assert [a.kind for a in sync(gh, failing, ctx3)] == ["skip-not-planned"]
    assert gh.store[1]["state"] == "closed"


def test_close_fixed_only_when_it_passes_on_every_target_it_failed_on() -> None:
    gh = FakeGitHub()
    sync(
        gh,
        [
            run("shop-chromium", result("Find a product", "failed", TIMEOUT)),
            run("shop-webkit", result("Find a product", "failed", TIMEOUT)),
        ],
        CTX1,
    )
    only_chromium = [run("shop-chromium", result("Find a product", "passed"))]
    assert sync(gh, only_chromium, CTX2, close_fixed=True) == []
    assert gh.store[1]["state"] == "open", "webkit was not run: not proven fixed"

    flaky = [
        run("shop-chromium", result("Find a product", "passed")),
        run("shop-webkit", result("Find a product", "flaky")),
    ]
    assert sync(gh, flaky, CTX2, close_fixed=True) == []

    both = [
        run("shop-chromium", result("Find a product", "passed")),
        run("shop-webkit", result("Find a product", "passed")),
    ]
    assert [a.kind for a in sync(gh, both, CTX2, close_fixed=True)] == ["close"]
    assert gh.store[1]["state"] == "closed"
    assert gh.store[1]["state_reason"] == "completed"


def test_people_s_text_in_the_body_is_kept() -> None:
    gh = FakeGitHub()
    failing = [run("shop-chromium", result("Find a product", "failed", TIMEOUT))]
    sync(gh, failing, CTX1)
    gh.store[1]["body"] = "Triage: site bug, see ticket 42\n\n" + gh.store[1]["body"] + "\n\nOwner: QA"
    sync(gh, failing, CTX2)
    body = gh.store[1]["body"]
    assert body.startswith("Triage: site bug")
    assert body.endswith("Owner: QA")
    assert body.count("bddkit:start") == 1


def test_known_defects_and_flaky_do_not_open_issues_by_default() -> None:
    runs = [run("shop-chromium", result("A", "known-defect"), result("B", "flaky"), result("C", "skipped"))]
    assert collect(runs) == []
    assert [f.outcome for f in collect(runs, ("failed", "flaky"))] == ["flaky"]


def test_new_issues_per_run_are_limited() -> None:
    gh = FakeGitHub()
    runs = [run("shop-chromium", *(result(f"S{i}", "failed") for i in range(5)))]
    kinds = [a.kind for a in sync(gh, runs, CTX1, max_new=2)]
    assert kinds.count("create") == 2
    assert kinds.count("skip-limit") == 3
    assert "limit" in issues.summary(plan(collect(runs), gh.issues("bdd-failure"), {}, CTX2, max_new=0), True)


def test_cli_dry_run_without_failures_needs_no_token(tmp_path: Path, monkeypatch: Any, capsys: Any) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    folder = tmp_path / "shop-chromium"
    folder.mkdir()
    (folder / "traceability.json").write_text(json.dumps(run("shop-chromium", result("A", "passed"))), encoding="utf-8")
    assert issues.main([str(folder / "traceability.json"), "--dry-run"]) == 0
    assert "No failing scenario" in capsys.readouterr().out


def test_reports_show_the_failed_step_error_and_pass_rate(tmp_path: Path) -> None:
    results = [
        traceability.Result("a", "ok", frozenset({"REQ-1"}), "passed", duration=1.5),
        traceability.Result(
            "b",
            "bad | pipe",
            frozenset({"REQ-1"}),
            "failed",
            "boom <x>",
            step="When I tap Go",
            evidence="evidence/b",
            duration=2,
        ),
    ]
    from bddkit.rules import Requirement

    built = traceability.build({"REQ-1": Requirement("REQ-1", "t", "high")}, results)
    assert traceability.pass_rate(built["counts"]) == 50.0
    md = traceability.to_markdown("t", built)
    assert "pass rate **50.0%**" in md
    assert "### Problems" in md
    assert "| 🔴 failed bad \\| pipe | When I tap Go | boom <x> | evidence/b |" in md
    html = traceability.to_html("t", built)
    assert "<h2>Problems</h2>" in html
    assert "boom &lt;x&gt;" in html
    assert 'href="evidence/b/"' in html

    folder = tmp_path / "p-chromium"
    folder.mkdir()
    (folder / "traceability.json").write_text(
        json.dumps({**built, "label": "p-chromium", "project": "p"}), encoding="utf-8"
    )
    text, ok = matrix.merge([folder / "traceability.json"])
    assert not ok
    assert "### Problems" in text
    assert "| p: bad \\| pipe | 🔴 p-chromium | boom <x> |" in text


# --- known defects ----------------------------------------------------------------------
DEFECT_TAGS = ["REQ-BOOK-1", "risk-high", "regression", "web", "defect-BLAZE-1"]
REASON = "defect-BLAZE-1: The purchase page shows a fixed flight"


def defect_result(name: str, outcome: str, tags: list[str] = DEFECT_TAGS) -> dict[str, Any]:
    message = {"known-defect": REASON, "failed": f"[XPASS(strict)] {REASON}"}.get(outcome, "")
    step = 'Then "Price" should show "{flight price}"' if outcome == "known-defect" else ""
    evidence = "evidence/test_purchase" if outcome == "known-defect" else ""
    return {**result(name, outcome, message, step), "tags": tags, "evidence": evidence}


def dsync(gh: FakeGitHub, runs: list[dict[str, Any]], ctx: Context, **kw: Any) -> list[issues.Action]:
    failures = collect(runs, known_defects=True)
    return apply(gh, plan(failures, gh.issues(issues.LABEL), passed_targets(runs), ctx, **kw))


def test_a_known_defect_gets_one_issue_for_all_its_scenarios_and_targets() -> None:
    gh = FakeGitHub()
    runs = [
        run(
            "blaze-chromium",
            defect_result("Purchase page price", "known-defect"),
            defect_result("Total", "known-defect"),
        ),
        run("blaze-webkit", defect_result("Purchase page price", "known-defect")),
    ]
    assert [a.kind for a in dsync(gh, runs, CTX1)] == ["create"]
    issue = gh.store[1]
    assert issue["title"] == "[bdd] shop: known defect BLAZE-1 - The purchase page shows a fixed flight"
    assert issue["labels"] == ["bdd-failure", "known-defect", "project:shop"]
    assert "Still reproduces" in issue["body"]
    assert "blaze-webkit · Purchase page price" in issue["body"]
    assert '-m "defect-BLAZE-1"' in issue["body"]
    assert '| 🟠 known-defect | Then "Price" should show "{flight price}" |' in issue["body"]
    assert "`evidence/test_purchase` (run artifacts)" in issue["body"]

    assert [a.kind for a in dsync(gh, runs, CTX2)] == ["update"]
    assert len(gh.store) == 1, "no duplicate on the next run"
    assert 1 not in gh.comments


def test_known_defects_are_off_unless_asked() -> None:
    runs = [run("blaze-chromium", defect_result("Purchase page price", "known-defect"))]
    assert collect(runs) == []


def test_a_fixed_known_defect_comments_once_and_opens_no_scenario_issue() -> None:
    gh = FakeGitHub()
    dsync(gh, [run("blaze-chromium", defect_result("Purchase page price", "known-defect"))], CTX1)
    fixed = [run("blaze-chromium", defect_result("Purchase page price", "failed"))]
    assert [a.kind for a in dsync(gh, fixed, CTX2, close_fixed=True)] == ["update"]
    assert len(gh.store) == 1, "the XPASS is reported on the defect's issue, not as a new one"
    assert "looks fixed" in gh.comments[1][0]
    assert "Looks fixed" in gh.store[1]["body"]
    assert gh.store[1]["state"] == "open", "still tagged: a person removes the tag first"
    dsync(gh, fixed, CTX2, close_fixed=True)
    assert len(gh.comments[1]) == 1, "a re-run of the same run does not comment again"


def test_known_defect_issue_closes_once_the_tag_is_gone_and_its_scenarios_pass() -> None:
    gh = FakeGitHub()
    dsync(gh, [run("blaze-chromium", defect_result("Purchase page price", "known-defect"))], CTX1)
    untagged = [t for t in DEFECT_TAGS if not t.startswith("defect-")]
    other_target = [run("blaze-webkit", defect_result("Purchase page price", "passed", untagged))]
    assert dsync(gh, other_target, CTX2, close_fixed=True) == [], "not run on chromium: not proven"
    still_tagged = [run("blaze-chromium", defect_result("Purchase page price", "known-defect"))]
    assert [a.kind for a in dsync(gh, still_tagged, CTX2, close_fixed=True)] == ["update"]
    done = [run("blaze-chromium", defect_result("Purchase page price", "passed", untagged))]
    assert [a.kind for a in dsync(gh, done, Context("o/r", "103", "u"), close_fixed=True)] == ["close"]
    assert gh.store[1]["state"] == "closed"


def test_a_closed_known_defect_that_still_reproduces_is_reopened() -> None:
    gh = FakeGitHub()
    runs = [run("blaze-chromium", defect_result("Purchase page price", "known-defect"))]
    dsync(gh, runs, CTX1)
    gh.store[1].update(state="closed", state_reason="completed")
    assert [a.kind for a in dsync(gh, runs, CTX2)] == ["reopen"]
    assert "Still reproduces" in gh.comments[1][0]


def test_scenario_failures_and_known_defects_live_side_by_side() -> None:
    gh = FakeGitHub()
    runs = [
        run(
            "blaze-chromium",
            defect_result("Purchase page price", "known-defect"),
            result("Find a flight", "failed", TIMEOUT, "When I tap Find Flights"),
        )
    ]
    assert sorted(a.kind for a in dsync(gh, runs, CTX1)) == ["create", "create"]
    assert sorted(i["title"] for i in gh.store.values()) == [
        "[bdd] shop: Find a flight fails",
        "[bdd] shop: known defect BLAZE-1 - The purchase page shows a fixed flight",
    ]


def test_a_known_defect_comments_only_for_a_new_scenario_or_target() -> None:
    gh = FakeGitHub()
    first = [run("blaze-chromium", {**defect_result("Purchase page price", "known-defect"), "step": ""})]
    dsync(gh, first, CTX1)
    same_case_now_with_step = [run("blaze-chromium", defect_result("Purchase page price", "known-defect"))]
    dsync(gh, same_case_now_with_step, CTX2)
    assert 1 not in gh.comments, "a step or error text that changed is not a new case"
    more = [
        run("blaze-chromium", defect_result("Purchase page price", "known-defect")),
        run("blaze-webkit", defect_result("Purchase page price", "known-defect")),
    ]
    dsync(gh, more, Context("o/r", "103", "u"))
    assert len(gh.comments[1]) == 1
    assert "blaze-webkit" in gh.comments[1][0]


def test_older_known_defect_issues_without_cases_get_no_comment_once() -> None:
    gh = FakeGitHub()
    runs = [run("blaze-chromium", defect_result("Purchase page price", "known-defect"))]
    dsync(gh, runs, CTX1)
    body = gh.store[1]["body"]
    state = issues.read_state(body)
    del state["cases"]
    gh.store[1]["body"] = issues.STATE.sub(lambda _: f"<!-- bddkit:state {json.dumps(state)} -->", body)
    more = [*runs, run("blaze-webkit", defect_result("Purchase page price", "known-defect"))]
    dsync(gh, more, CTX2)
    assert 1 not in gh.comments, "no comment while cases are first recorded"
    assert "cases" in issues.read_state(gh.store[1]["body"])
