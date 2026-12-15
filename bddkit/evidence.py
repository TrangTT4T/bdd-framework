"""Evidence: logs without secrets, a run record, and a tamper-evident manifest.

What every run leaves in ``reports/``::

    log-<worker>.jsonl   one JSON object per log line, secrets masked
    run.json             project, platform, target, versions, commit, outcome counts
    traceability.md/json requirement -> scenarios -> outcome
    junit.xml            for any CI (Jenkins, GitLab, Azure DevOps read it natively)
    evidence/<test>/     per failed step: screenshot, page source (masked), JSON with the error
    artifacts/           Playwright traces / screenshots of failed tests
    manifest.json        SHA-256 of every file above

    python -m bddkit.evidence reports      # verify a copied report: exit 1 if anything changed
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import sys
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MASK = "***"
MANIFEST = "manifest.json"
_SLUG = re.compile(r"[^A-Za-z0-9._-]+")


def reset_folder(folder: Path) -> None:
    """Empty ``folder`` but keep it (in a container it is a mounted volume)."""
    folder.mkdir(parents=True, exist_ok=True)
    for entry in folder.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def slug(text: str, limit: int = 100) -> str:
    return _SLUG.sub("_", text).strip("_")[:limit] or "unnamed"


def redact(text: str, secrets: Iterable[str]) -> str:
    """Replace every secret value in ``text`` with ``***`` (longest first; empty ones ignored)."""
    for secret in sorted({s for s in secrets if s}, key=len, reverse=True):
        text = text.replace(secret, MASK)
    return text


class JsonLineFormatter(logging.Formatter):
    def __init__(self, secrets: Iterable[str] = (), static: Mapping[str, str] | None = None) -> None:
        super().__init__()
        self._secrets = tuple(secrets)
        self._static = dict(static or {})

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage(), self._secrets),
            **self._static,
        }
        if record.exc_info:
            entry["exception"] = redact(self.formatException(record.exc_info), self._secrets)
        return json.dumps(entry, ensure_ascii=False)


class RedactingFilter(logging.Filter):
    """Masks secrets in every record that reaches a handler (the terminal, pytest's report)."""

    def __init__(self, secrets: Iterable[str]) -> None:
        super().__init__()
        self._secrets = tuple(s for s in secrets if s)

    def filter(self, record: logging.LogRecord) -> bool:
        if self._secrets:
            record.msg = redact(record.getMessage(), self._secrets)
            record.args = None
        return True


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(folder: Path) -> Path:
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name != MANIFEST)
    manifest = {
        "created": datetime.now(tz=UTC).isoformat(timespec="seconds"),
        "files": {p.relative_to(folder).as_posix(): sha256(p) for p in files},
    }
    target = folder / MANIFEST
    target.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return target


def verify_manifest(folder: Path) -> list[str]:
    """Problems found (empty = every listed file is present and unchanged)."""
    manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    problems = []
    for name, expected in manifest["files"].items():
        path = folder / name
        if not path.is_file():
            problems.append(f"missing: {name}")
        elif sha256(path) != expected:
            problems.append(f"changed: {name}")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0] if args else "reports")
    problems = verify_manifest(folder)
    for problem in problems:
        print(problem)  # noqa: T201 - command-line tool
    print(f"{folder}: {'NOT OK' if problems else 'OK'}")  # noqa: T201
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
