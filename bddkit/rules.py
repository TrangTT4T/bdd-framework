"""Requirement registry and the tag rules every scenario follows (from the ATEST03 mock project).

``projects/<name>/requirements.toml``::

    [REQ-LOGIN-01]
    title = "A registered user can log in"
    risk = "high"          # low | medium | high (likelihood x impact, banded)

Rules for each scenario (project.yaml ``tag_rules: strict``):
* at least one ``@REQ-...`` tag, every one in the registry;
* exactly one ``@risk-*`` tag, equal to the highest risk of its requirements;
* exactly one of ``@smoke`` / ``@regression``;
* ``@defect-<ID>`` only for IDs listed under ``known_defects`` in project.yaml;
* ``@manual`` scenarios need only a requirement (they are skipped, and listed as MANUAL).

Platform tags choose where a scenario runs: ``@web``, ``@android``, ``@ios``, ``@mobile-app``
(android or ios). A scenario without one runs on every platform.

Pure logic: no pytest. Unit-tested in tests/unit/test_rules.py.
"""

from __future__ import annotations

import tomllib
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

RISK_ORDER = {"low": 1, "medium": 2, "high": 3}
SUITE_TAGS = frozenset({"smoke", "regression"})
REQUIREMENT_PREFIX = "REQ-"
DEFECT_PREFIX = "defect-"
SPECIFIC_PLATFORM_TAGS = frozenset({"web", "android", "ios"})
MOBILE_APP_TAG = "mobile-app"


@dataclass(frozen=True)
class Requirement:
    id: str
    title: str
    risk: str


def load_registry(path: Path) -> dict[str, Requirement]:
    if not path.is_file():
        return {}
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    registry = {}
    for req_id, entry in data.items():
        if not req_id.startswith(REQUIREMENT_PREFIX):
            raise ValueError(f"{path.name}: requirement ids start with {REQUIREMENT_PREFIX!r}, got {req_id!r}")
        risk = str(entry.get("risk", ""))
        if risk not in RISK_ORDER:
            raise ValueError(f"{path.name}: {req_id} has risk {risk!r}; use low, medium or high")
        registry[req_id] = Requirement(req_id, str(entry.get("title", "")), risk)
    return registry


def requirement_tags(tags: Iterable[str]) -> list[str]:
    return sorted(t for t in tags if t.startswith(REQUIREMENT_PREFIX))


def defect_tags(tags: Iterable[str]) -> list[str]:
    return sorted(t.removeprefix(DEFECT_PREFIX) for t in tags if t.startswith(DEFECT_PREFIX))


def runs_on(tags: Collection[str], platform: str) -> bool:
    """True when a scenario with ``tags`` belongs on ``platform``.

    A specific tag (@web, @android, @ios) decides; otherwise @mobile-app means android or ios;
    no platform tag at all means every platform. So a feature tagged @mobile-app can hold an
    @ios-only scenario.
    """
    specific = set(tags) & SPECIFIC_PLATFORM_TAGS
    if specific:
        return platform in specific
    if MOBILE_APP_TAG in tags:
        return platform in {"android", "ios"}
    return True


def tag_problems(tags: Iterable[str], registry: Mapping[str, Requirement], known_defects: Collection[str]) -> list[str]:
    """Every broken rule for one scenario (empty list = valid)."""
    tags = set(tags)
    problems: list[str] = []
    reqs = requirement_tags(tags)
    if not reqs:
        problems.append("no @REQ-... tag")
    unknown = [r for r in reqs if r not in registry]
    if unknown:
        problems.append(f"unknown requirement(s) {unknown}: add them to requirements.toml")
    unknown_defects = [d for d in defect_tags(tags) if d not in known_defects]
    if unknown_defects:
        problems.append(f"unknown defect(s) {unknown_defects}: list them under known_defects in project.yaml")
    if "manual" in tags:
        return problems
    risks = sorted(t.removeprefix("risk-") for t in tags if t.startswith("risk-"))
    if len(risks) != 1:
        problems.append(f"needs exactly one @risk-* tag, found {['risk-' + r for r in risks]}")
    elif reqs and not unknown:
        expected = max((registry[r].risk for r in reqs), key=RISK_ORDER.__getitem__)
        if risks[0] != expected:
            problems.append(f"@risk-{risks[0]} but requirements.toml says {expected} for {reqs}")
    suites = sorted(tags & SUITE_TAGS)
    if len(suites) != 1:
        problems.append(f"needs exactly one of @smoke/@regression, found {suites}")
    return problems
