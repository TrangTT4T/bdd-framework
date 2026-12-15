"""Reserve -> purchase -> confirmation. Selectors at the bottom of each class."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from bddkit.pages import WebPage, page_action
from pages.money import parse_money


@dataclass(frozen=True)
class Flight:
    number: str
    airline: str
    price: Decimal

    @property
    def name(self) -> str:  # how @page_action logs it
        return f"{self.airline} {self.number} ${self.price}"


@dataclass(frozen=True)
class CostSummary:
    price: Decimal
    fees: Decimal
    total: Decimal


class ReservePage(WebPage):
    PATH = "/reserve.php"

    def wait_until_loaded(self) -> None:
        self.find(self._rows).first.wait_for()

    def flights(self) -> list[Flight]:
        found = []
        for row in self.find(self._rows).all():
            cells = row.locator("td").all_inner_texts()
            found.append(Flight(number=cells[1], airline=cells[2], price=parse_money(cells[5])))
        return found

    @page_action
    def choose_cheapest(self) -> tuple[Flight, PurchasePage]:
        flights = self.flights()
        cheapest = min(flights, key=lambda f: f.price)
        button = self.find(self._rows).nth(flights.index(cheapest)).locator(self._choose)
        return cheapest, self.go_to(PurchasePage, button.click)

    # --- Locators ---------------------------------------------------------------
    _rows = "table.table tbody tr"
    _choose = "input[type=submit]"


class PurchasePage(WebPage):
    PATH = "/purchase.php"

    def wait_until_loaded(self) -> None:
        self.find(self._purchase).wait_for()

    def summary(self) -> CostSummary:
        text = self.find(self._summary).inner_text()

        def line(label: str) -> Decimal:
            for row in text.splitlines():
                if row.strip().startswith(label):
                    return parse_money(row.split(":", 1)[1])
            raise AssertionError(f"the purchase page shows no '{label}' line:\n{text}")

        return CostSummary(price=line("Price"), fees=line("Arbitrary Fees and Taxes"), total=line("Total Cost"))

    @page_action
    def buy(self, name: str, card_number: str) -> ConfirmationPage:
        self.fill_verified(self._name, name)
        self.fill_verified(self._card, card_number)
        return self.go_to(ConfirmationPage, self.find(self._purchase).click)

    # --- Locators ---------------------------------------------------------------
    _summary = "div.container:has(h2)"
    _name = "#inputName"
    _card = "#creditCardNumber"
    _purchase = "input[type=submit]"


class ConfirmationPage(WebPage):
    PATH = "/confirmation.php"

    def wait_until_loaded(self) -> None:
        self.find(self._table).wait_for()

    def amount(self) -> Decimal:
        return parse_money(self.find(self._amount).inner_text())

    # --- Locators ---------------------------------------------------------------
    _table = "table.table"
    _amount = "table.table tr:has(td:text-is('Amount')) td:nth-child(2)"
