"""Money read from the screen: ``$472.56``, ``914.76``, ``555 USD`` -> Decimal, never float."""

from __future__ import annotations

import re
from decimal import Decimal

_AMOUNT = re.compile(r"-?\d+(?:\.\d+)?")


def parse_money(text: str) -> Decimal:
    found = _AMOUNT.search(text.replace(",", ""))
    if found is None:
        raise ValueError(f"no amount in {text!r}")
    return Decimal(found.group())
