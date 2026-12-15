"""``@page_action``: every business action of a page object is logged, timed and named.

    class SearchPage(BasePage):
        @page_action
        def search(self, term: str) -> ResultsPage: ...

One log line per call (``ACTION SearchPage.search(jacket) 312 ms`` or ``failed after``) and, on
the web, the browser calls it makes are grouped under that title in the Playwright trace.
Arguments named like a secret are written ``***``.
"""

from __future__ import annotations

import contextlib
import functools
import inspect
import logging
import time
from collections.abc import Callable
from enum import Enum
from typing import Any, cast

log = logging.getLogger("bddkit.pages")

SECRET_NAMES = frozenset({"password", "secret", "token", "pin", "otp"})
MAX_ARGUMENT_LENGTH = 60


def describe(value: object) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    name = getattr(value, "name", None)
    if isinstance(name, str):
        return name
    text = str(value)
    return text if len(text) <= MAX_ARGUMENT_LENGTH else text[: MAX_ARGUMENT_LENGTH - 3] + "..."


def call_title(method: Callable[..., Any], owner: object, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    signature = inspect.signature(method)
    bound = signature.bind(owner, *args, **kwargs)
    shown = []
    for name, value in list(bound.arguments.items())[1:]:  # skip self
        text = "***" if name.lower() in SECRET_NAMES else describe(value)
        keyword_only = signature.parameters[name].kind is inspect.Parameter.KEYWORD_ONLY
        shown.append(f"{name}={text}" if keyword_only else text)
    return f"{type(owner).__name__}.{method.__name__}({', '.join(shown)})"


def _tracing(owner: Any) -> Any:
    """The Playwright tracing of a web page object; None for mobile page objects."""
    page = getattr(owner, "page", None)
    context = getattr(page, "context", None)
    return getattr(context, "tracing", None)


def page_action[F: Callable[..., Any]](method: F) -> F:
    @functools.wraps(method)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        title = call_title(method, self, args, kwargs)
        tracing = _tracing(self)
        if tracing is not None:
            tracing.group(title)
        started = time.perf_counter()
        try:
            result = method(self, *args, **kwargs)
        except BaseException:
            log.warning("ACTION %s failed after %d ms", title, _elapsed_ms(started))
            raise
        finally:
            if tracing is not None:
                with contextlib.suppress(Exception):
                    tracing.group_end()
        log.info("ACTION %s %d ms", title, _elapsed_ms(started))
        return result

    return cast(F, wrapper)


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
