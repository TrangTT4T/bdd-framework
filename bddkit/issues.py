"""Open a GitHub issue for every failing scenario - one issue per scenario, never a duplicate.

    python -m bddkit.issues all-reports/*/traceability.json [--dry-run] [--close-fixed] [--flaky]

Reads the traceability.json of every job of a CI run and keeps the repository's issues in step:

* a scenario fails and no issue exists      -> a new issue (labels ``bdd-failure``, ``project:<name>``)
* an OPEN issue for it exists               -> that issue is updated: how often, on which
                                               targets, the last run. A comment only when the
                                               failure is NEW (another error, another target)
* a CLOSED issue for it exists              -> reopened with a "failing again" comment
                                               (unless it was closed as "not planned")
* with --close-fixed: an open issue whose scenario passed in this run on every target it had
  failed on -> commented and closed

Duplicates are avoided by a fingerprint, ``project + feature + scenario`` (the rows of a
Scenario Outline share one issue), written into the issue body as a hidden HTML comment. The
issues are found again by their label, not by search (search is indexed late), so a second job
or a re-run finds the same issue. Text written by people above or below the bddkit block of the
body is kept: only the block between the markers is rewritten.

Known defects (@defect-ID, xfail) never open issues: they are already tracked. A scenario whose
known defect got fixed fails strictly (XPASS) and does open one: remove the tag.

Needs GITHUB_TOKEN (or GH_TOKEN) with ``issues: write`` and GITHUB_REPOSITORY. --dry-run only
reads and prints what it would do. Pure planning logic (``plan``) is separate from the GitHub
calls, and unit-tested with a fake client.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from bddkit.traceability import OUTCOME_ICON

LABEL = "bdd-failure"
LABEL_COLOUR = "d73a4a"
FINGERPRINT = re.compile(r"<!-- bddkit:fingerprint=([0-9a-f]{12}) -->")
STATE = re.compile(r"<!-- bddkit:state (\{.*?\}) -->", re.S)
BLOCK = re.compile(r"<!-- bddkit:start -->.*<!-- bddkit:end -->", re.S)
MAX_NEW_DEFAULT = 10  # a site that is down fails everything: do not open 40 issues at once


# --- what failed in this run -----------------------------------------------------------
@dataclass
class Failure:
    """One scenario that failed somewhere in this run (all its targets and outline rows)."""

    project: str
    feature: str
    scenario: str  # without the outline row
    tags: list[str]
    targets: dict[str, dict[str, Any]] = field(default_factory=dict)  # label -> result

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.project, self.feature, self.scenario)

    @property
    def outcome(self) -> str:
        return "failed" if any(r["outcome"] == "failed" for r in self.targets.values()) else "flaky"

    def error_keys(self) -> set[str]:
        return {error_key(label, r) for label, r in self.targets.items()}


def base_name(name: str) -> str:
    """``Search [Paris-Rome]`` -> ``Search``: the rows of one outline share an issue."""
    return re.sub(r" \[[^\]]*\]$", "", name)


def fingerprint(project: str, feature: str, scenario: str) -> str:
    return hashlib.sha256(f"{project}\n{feature}\n{base_name(scenario)}".encode()).hexdigest()[:12]


def error_key(label: str, result: Mapping[str, Any]) -> str:
    """Same target + same step + same first error line = the same failure seen again.
    Numbers are masked so a timeout of 10012 ms and one of 10034 ms are the same failure."""
    first = (result.get("message") or "").strip().splitlines()[:1]
    text = re.sub(r"\d+", "N", first[0] if first else "")[:120]
    return hashlib.sha256(f"{label}\n{result.get('step', '')}\n{text}".encode()).hexdigest()[:10]


def load_runs(paths: Iterable[Path]) -> list[dict[str, Any]]:
    runs = []
    for path in sorted(paths):
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("label", path.parent.name)
        runs.append(data)
    return runs


def collect(runs: Iterable[Mapping[str, Any]], outcomes: Iterable[str] = ("failed",)) -> list[Failure]:
    wanted = set(outcomes)
    found: dict[str, Failure] = {}
    for run in runs:
        for result in run.get("results", []):
            if result["outcome"] not in wanted:
                continue
            project = run.get("project", "")
            key = fingerprint(project, result.get("feature", ""), result["name"])
            failure = found.setdefault(
                key, Failure(project, result.get("feature", ""), base_name(result["name"]), result.get("tags", []))
            )
            label = run["label"]
            if result["name"] != failure.scenario:  # outline row: keep it visible
                label = f"{label} [{result['name'][len(failure.scenario) + 2 : -1]}]"
            failure.targets.setdefault(label, result)
    return list(found.values())


def passed_targets(runs: Iterable[Mapping[str, Any]]) -> dict[str, set[str]]:
    """fingerprint -> run labels where the scenario ran and EVERY row of it passed."""
    seen: dict[tuple[str, str], bool] = {}
    for run in runs:
        for result in run.get("results", []):
            key = (fingerprint(run.get("project", ""), result.get("feature", ""), result["name"]), run["label"])
            if result["outcome"] in {"skipped", "manual"}:
                continue
            seen[key] = seen.get(key, True) and result["outcome"] == "passed"
    passed: dict[str, set[str]] = {}
    for (key, label), ok in seen.items():
        if ok:
            passed.setdefault(key, set()).add(label)
    return passed


# --- the issue text ----------------------------------------------------------------------
@dataclass
class Context:
    """Where this run happened (from the GitHub Actions environment)."""

    repository: str = ""
    run_id: str = ""
    run_url: str = ""
    sha: str = ""
    ref: str = ""

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Context:
        env = os.environ if env is None else env
        server = env.get("GITHUB_SERVER_URL", "https://github.com")
        repository = env.get("GITHUB_REPOSITORY", "")
        run_id = env.get("GITHUB_RUN_ID", "")
        url = f"{server}/{repository}/actions/runs/{run_id}" if repository and run_id else ""
        return cls(repository, run_id, url, env.get("GITHUB_SHA", "")[:7], env.get("GITHUB_REF_NAME", ""))

    def run_link(self) -> str:
        if self.run_url:
            return f"[run {self.run_id}]({self.run_url})"
        return "a local run"


def title(failure: Failure) -> str:
    kind = "is flaky" if failure.outcome == "flaky" else "fails"
    return f"[bdd] {failure.project}: {failure.scenario} {kind}"[:250]


def labels(failure: Failure) -> list[str]:
    extra = ["flaky"] if failure.outcome == "flaky" else []
    return [LABEL, f"project:{failure.project}", *extra]


def _cell(text: str, limit: int = 300) -> str:
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def block(failure: Failure, state: Mapping[str, Any], context: Context) -> str:
    """The part of the body bddkit owns; rewritten on every run."""
    requirements = ", ".join(t for t in failure.tags if t.startswith("REQ-")) or "-"
    risk = next((t.removeprefix("risk-") for t in failure.tags if t.startswith("risk-")), "-")
    lines = [
        "<!-- bddkit:start -->",
        f"<!-- bddkit:fingerprint={failure.fingerprint} -->",
        f"<!-- bddkit:state {json.dumps(state, sort_keys=True)} -->",
        f"**Project** `{failure.project}` · **Feature** {failure.feature or '-'} · "
        f"**Requirements** {requirements} · **Risk** {risk}",
        "",
        f"**Scenario:** {failure.scenario}",
        "",
        f"Last seen in {context.run_link()}"
        + (f" on `{context.ref}` @ `{context.sha}`" if context.sha else "")
        + f" · seen in **{state['count']}** run(s) · first in {state.get('first_run') or '-'}",
        "",
        "| Target | Outcome | Failed step | Error | Evidence |",
        "|---|---|---|---|---|",
    ]
    for label, result in sorted(failure.targets.items()):
        outcome = f"{OUTCOME_ICON.get(result['outcome'], '')} {result['outcome']}"
        evidence = f"`{result['evidence']}` (run artifacts)" if result.get("evidence") else "-"
        lines.append(
            f"| {_cell(label)} | {outcome} | {_cell(result.get('step') or '-')} "
            f"| {_cell(result.get('message') or '-')} | {evidence} |"
        )
    lines += [
        "",
        "Reproduce locally:",
        "",
        "```bash",
        f'python -m pytest tests/test_scenarios.py --project {failure.project} -k "{_k(failure.scenario)}"',
        "```",
        "",
        "_Opened and updated by `bddkit.issues`. Closed automatically once the scenario passes again "
        "on every target above. Text you add outside this block is kept._",
        "<!-- bddkit:end -->",
    ]
    return "\n".join(lines)


def _k(scenario: str) -> str:
    """A -k expression for the scenario: pytest-bdd names the test after it."""
    words = re.findall(r"[A-Za-z0-9]+", scenario.lower())
    return " and ".join(words[:6]) or scenario


def body_with_block(body: str, new_block: str) -> str:
    if BLOCK.search(body or ""):
        return BLOCK.sub(lambda _: new_block, body)
    return f"{new_block}\n\n{body}".strip() if body else new_block


def read_state(body: str) -> dict[str, Any]:
    match = STATE.search(body or "")
    if not match:
        return {}
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}


# --- deciding what to do (pure) ------------------------------------------------------------
@dataclass
class Action:
    kind: str  # create update reopen close skip-not-planned skip-limit
    fingerprint: str
    title: str
    number: int | None = None
    body: str = ""
    labels: list[str] = field(default_factory=list)
    comment: str = ""
    url: str = ""


def plan(
    failures: list[Failure],
    issues: list[Mapping[str, Any]],
    passed: Mapping[str, set[str]],
    context: Context,
    close_fixed: bool = False,
    max_new: int = MAX_NEW_DEFAULT,
) -> list[Action]:
    """What to do with the repository's issues. ``issues`` are the ones labelled bdd-failure."""
    by_fingerprint: dict[str, Mapping[str, Any]] = {}
    for issue in sorted(issues, key=lambda i: i["number"]):  # newest wins
        match = FINGERPRINT.search(issue.get("body") or "")
        if match:
            by_fingerprint[match.group(1)] = issue
    run_ref = context.run_link()
    actions: list[Action] = []
    new = 0
    for failure in sorted(failures, key=lambda f: (f.project, f.scenario)):
        issue = by_fingerprint.get(failure.fingerprint)
        old = read_state(issue.get("body", "")) if issue else {}
        already_counted = bool(context.run_id) and old.get("last_run_id") == context.run_id
        known = set(old.get("errors", []))
        state = {
            "count": old.get("count", 0) + (0 if already_counted else 1),
            "first_run": old.get("first_run") or run_ref,
            "last_run_id": context.run_id,
            "errors": sorted(known | failure.error_keys())[-50:],
            "targets": sorted(set(old.get("targets", [])) | {t.split(" ")[0] for t in failure.targets}),
        }
        text = block(failure, state, context)
        if issue is None:
            if new >= max_new:
                actions.append(Action("skip-limit", failure.fingerprint, title(failure)))
                continue
            new += 1
            actions.append(Action("create", failure.fingerprint, title(failure), body=text, labels=labels(failure)))
            continue
        number, url = issue["number"], issue.get("html_url", "")
        body = body_with_block(issue.get("body") or "", text)
        if issue.get("state") == "closed":
            if issue.get("state_reason") == "not_planned":
                actions.append(Action("skip-not-planned", failure.fingerprint, issue["title"], number, url=url))
                continue
            comment = f"🔴 Failing again in {run_ref}: reopened.\n\n{_targets_list(failure)}"
            actions.append(
                Action("reopen", failure.fingerprint, issue["title"], number, body, comment=comment, url=url)
            )
            continue
        fresh = failure.error_keys() - known
        comment = ""
        if fresh and not already_counted:
            comment = f"🔴 A new failure in {run_ref}:\n\n{_targets_list(failure)}"
        actions.append(Action("update", failure.fingerprint, issue["title"], number, body, comment=comment, url=url))
    if close_fixed:
        failing = {f.fingerprint for f in failures}
        for key, issue in by_fingerprint.items():
            if issue.get("state") != "open" or key in failing:
                continue
            targets = set(read_state(issue.get("body", "")).get("targets", []))
            if targets and targets <= passed.get(key, set()):
                comment = f"🟢 Passed in {run_ref} on {', '.join(sorted(targets))}: closing."
                url = issue.get("html_url", "")
                actions.append(Action("close", key, issue["title"], issue["number"], comment=comment, url=url))
    return actions


def _targets_list(failure: Failure) -> str:
    return "\n".join(
        f"- **{label}** - {r.get('step') or 'no step'}: `{_cell(r.get('message') or '-', 200)}`"
        for label, r in sorted(failure.targets.items())
    )


# --- GitHub ------------------------------------------------------------------------------
class GitHub(Protocol):
    def issues(self, label: str) -> list[dict[str, Any]]: ...
    def ensure_label(self, name: str, colour: str) -> None: ...
    def create(self, title: str, body: str, labels: list[str]) -> dict[str, Any]: ...
    def edit(self, number: int, **fields: Any) -> dict[str, Any]: ...
    def comment(self, number: int, body: str) -> None: ...


class RestGitHub:
    """The few REST calls needed, with the standard library only."""

    def __init__(self, repository: str, token: str, api: str = "https://api.github.com") -> None:
        self.base = f"{api.rstrip('/')}/repos/{repository}"
        self.token = token

    def _call(self, method: str, path: str, payload: Mapping[str, Any] | None = None) -> Any:
        if not self.base.startswith("https://"):
            raise ValueError(f"GitHub API must be https: {self.base}")
        request = urllib.request.Request(  # noqa: S310 - https checked above
            self.base + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "bddkit-issues",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - fixed https host
            raw = response.read()
        return json.loads(raw) if raw else None

    def issues(self, label: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for page in range(1, 51):
            batch = self._call("GET", f"/issues?labels={label}&state=all&per_page=100&page={page}")
            found += [i for i in batch if "pull_request" not in i]
            if len(batch) < 100:
                break
        return found

    def ensure_label(self, name: str, colour: str) -> None:
        try:
            self._call("POST", "/labels", {"name": name, "color": colour})
        except urllib.error.HTTPError as error:
            if error.code != 422:  # 422: it exists already
                raise

    def create(self, title: str, body: str, labels: list[str]) -> dict[str, Any]:
        return self._call("POST", "/issues", {"title": title, "body": body, "labels": labels})

    def edit(self, number: int, **fields: Any) -> dict[str, Any]:
        return self._call("PATCH", f"/issues/{number}", fields)

    def comment(self, number: int, body: str) -> None:
        self._call("POST", f"/issues/{number}/comments", {"body": body})


def apply(github: GitHub, actions: list[Action]) -> list[Action]:
    for action in actions:
        if action.kind == "create":
            for name in action.labels:
                github.ensure_label(name, LABEL_COLOUR if name == LABEL else "ededed")
            created = github.create(action.title, action.body, action.labels)
            action.number, action.url = created["number"], created.get("html_url", "")
        elif action.kind == "update":
            github.edit(action.number, body=action.body)
            if action.comment:
                github.comment(action.number, action.comment)
        elif action.kind == "reopen":
            github.edit(action.number, body=action.body, state="open")
            github.comment(action.number, action.comment)
        elif action.kind == "close":
            github.comment(action.number, action.comment)
            github.edit(action.number, state="closed", state_reason="completed")
    return actions


VERB = {
    "create": "🆕 opened",
    "update": "🔁 updated",
    "reopen": "♻️ reopened",
    "close": "✅ closed (passes again)",
    "skip-not-planned": "⏭️ left closed (not planned)",
    "skip-limit": "⏸️ not opened (limit of new issues per run reached)",
}


WOULD = {"create", "update", "reopen", "close"}


def summary(actions: list[Action], dry_run: bool) -> str:
    head = "## Failure issues" + (" (dry run: nothing changed)" if dry_run else "")
    if not actions:
        return f"{head}\n\n🟢 No failing scenario: no issue to open or update.\n"
    lines = [head, "", "| | Issue | Scenario |", "|---|---|---|"]
    for a in actions:
        ref = f"[#{a.number}]({a.url})" if a.number and a.url else (f"#{a.number}" if a.number else "new")
        verb = ("would be " if dry_run and a.kind in WOULD else "") + VERB[a.kind]
        verb += " + comment" if a.comment and a.kind == "update" else ""
        lines.append(f"| {verb} | {ref} | {a.title} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="python -m bddkit.issues", description=__doc__.split("\n")[0])
    parser.add_argument("reports", nargs="*", type=Path, help="traceability.json files")
    parser.add_argument("--dry-run", action="store_true", help="read only; print what would change")
    parser.add_argument("--close-fixed", action="store_true", help="close issues whose scenario passes again")
    parser.add_argument("--flaky", action="store_true", help="open issues for flaky scenarios too")
    parser.add_argument("--max-new", type=int, default=MAX_NEW_DEFAULT, help="new issues per run at most")
    args = parser.parse_args(argv)

    runs = load_runs(args.reports)
    failures = collect(runs, ("failed", "flaky") if args.flaky else ("failed",))
    context = Context.from_env()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN", "")
    if not context.repository or not token:
        if failures or not args.dry_run:
            sys.stderr.write("GITHUB_REPOSITORY and GITHUB_TOKEN are needed to read the issues.\n")
            return 2
        sys.stdout.write(summary([], True))
        return 0
    github = RestGitHub(context.repository, token, os.environ.get("GITHUB_API_URL", "https://api.github.com"))
    actions = plan(failures, github.issues(LABEL), passed_targets(runs), context, args.close_fixed, args.max_new)
    if not args.dry_run:
        apply(github, actions)
    sys.stdout.write(summary(actions, args.dry_run))
    return 0


if __name__ == "__main__":
    sys.exit(main())
