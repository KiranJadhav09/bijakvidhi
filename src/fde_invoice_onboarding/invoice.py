"""The internal invoice model. Amounts are exact decimals, never floats."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class Party:
    name: str
    vat: str
    street: str
    city: str
    postcode: str
    country: str


@dataclass
class Line:
    id: str
    name: str
    code: str
    quantity: Decimal
    unit: str
    price: Decimal
    tax_category: str  # S = standard or reduced rate, E = exempt
    tax_rate: Decimal

    @property
    def net(self) -> Decimal:
        return money(self.quantity * self.price)


@dataclass
class Invoice:
    number: str
    issue_date: date
    due_date: date
    type_code: str  # 380 = invoice, 381 = credit note
    currency: str
    buyer_reference: str
    order_reference: str
    iban: str
    seller: Party
    buyer: Party
    exemption_reason: str = ""
    lines: list[Line] = field(default_factory=list)

    def taxes(self) -> dict[tuple[str, Decimal], tuple[Decimal, Decimal]]:
        """Taxable amount and tax for each category and rate."""
        base = defaultdict(Decimal)
        for line in self.lines:
            base[line.tax_category, line.tax_rate] += line.net
        return {key: (net, money(net * key[1] / 100)) for key, net in base.items()}

    @property
    def net(self) -> Decimal:
        return sum((line.net for line in self.lines), Decimal("0.00"))

    @property
    def tax(self) -> Decimal:
        return sum((tax for _, tax in self.taxes().values()), Decimal("0.00"))

    @property
    def gross(self) -> Decimal:
        return self.net + self.tax
