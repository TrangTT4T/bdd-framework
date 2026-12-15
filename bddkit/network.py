"""Web network control: an allow-list of hosts, console errors, dialogs.

Blocking third-party hosts (ads, trackers, chat widgets) makes runs faster and stable, and keeps
test traffic away from systems that are not under test. Pure host matching is unit-tested.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

ALWAYS_ALLOWED = ("127.0.0.1", "localhost")


def host_allowed(url: str, allowed: Collection[str]) -> bool:
    """``allowed`` empty = everything. A host matches itself and its sub-domains."""
    if not allowed:
        return True
    scheme = urlsplit(url).scheme
    if scheme in {"data", "blob", "about", "file"}:
        return True
    host = (urlsplit(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in (*allowed, *ALWAYS_ALLOWED))


@dataclass
class BrowserMonitor:
    allowed: tuple[str, ...] = ()
    blocked: Counter[str] = field(default_factory=Counter)
    console_errors: list[str] = field(default_factory=list)
    dialogs: list[str] = field(default_factory=list)

    def attach(self, context: Any) -> None:
        if self.allowed:
            context.route("**/*", self._route)
        context.on("page", self._watch)
        for page in context.pages:
            self._watch(page)

    def _route(self, route: Any) -> None:
        url = route.request.url
        if host_allowed(url, self.allowed):
            route.fallback()
        else:
            self.blocked[urlsplit(url).hostname or url] += 1
            route.abort()

    def _watch(self, page: Any) -> None:
        page.on("console", lambda m: m.type == "error" and self.console_errors.append(m.text[:300]))
        page.on("dialog", self._dialog)

    def _dialog(self, dialog: Any) -> None:
        self.dialogs.append(f"{dialog.type}: {dialog.message}"[:300])
        dialog.accept()

    def as_dict(self) -> dict[str, Any]:
        return {
            "console_errors": self.console_errors[-20:],
            "dialogs": self.dialogs[-20:],
            "blocked_hosts": dict(self.blocked),
        }
