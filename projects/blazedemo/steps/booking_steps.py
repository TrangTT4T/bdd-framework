"""Steps of BlazeDemo that need arithmetic. They talk to page objects, never to Playwright."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from pages.flights import Flight, PurchasePage, ReservePage
from pytest_bdd import then, when

from bddkit.app import App


@dataclass
class Booking:
    """What one scenario chose and saw (a fresh one per scenario)."""

    flight: Flight | None = None
    purchase: PurchasePage | None = None
    total: object = None


@pytest.fixture
def booking() -> Booking:
    return Booking()


@when("I choose the cheapest flight")
def choose_cheapest(app: App, booking: Booking) -> None:
    booking.flight, booking.purchase = app.on(ReservePage).choose_cheapest()


@then("the total cost is the price plus the fees")
def total_is_sum(booking: Booking) -> None:
    assert booking.purchase is not None
    summary = booking.purchase.summary()
    assert summary.total == summary.price + summary.fees, f"{summary.price} + {summary.fees} != {summary.total}"


@then("the purchase page shows the price of the chosen flight")
def shows_chosen_price(booking: Booking) -> None:
    assert booking.purchase is not None
    assert booking.flight is not None
    shown = booking.purchase.summary().price
    assert shown == booking.flight.price, f"chose {booking.flight.name}, the purchase page says {shown}"


@when("I buy it with the test card")
def buy(app: App, booking: Booking) -> None:
    assert booking.purchase is not None
    booking.total = booking.purchase.summary().total
    confirmation = booking.purchase.buy(app.v("{random name}"), app.v("{test card}"))
    app.data.remember("confirmed amount", str(confirmation.amount()))


@then("the confirmed amount is the total cost")
def confirmed_is_total(app: App, booking: Booking) -> None:
    confirmed = app.v("{confirmed amount}")
    assert confirmed == str(booking.total), f"confirmed {confirmed}, total cost was {booking.total}"
