from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from fde_invoice_onboarding.invoice import Invoice, Line, Party
from fde_invoice_onboarding.rules import RULES, RuleChecker
from fde_invoice_onboarding.ubl import to_ubl

needs_rules = pytest.mark.skipif(not RULES.exists(), reason="run `make data` first")


@pytest.fixture(scope="module")
def checker():
    return RuleChecker()


@pytest.fixture
def invoice():
    seller = Party("Demo Seller", "BE0000001234", "Teststraat 1", "Gent", "9000", "BE")
    buyer = Party("Demo Buyer", "BE0000005678", "Teststraat 2", "Leuven", "3000", "BE")
    return Invoice(
        number="INV-1",
        issue_date=date(2026, 5, 4),
        due_date=date(2026, 6, 3),
        type_code="380",
        currency="EUR",
        buyer_reference="REF-1",
        order_reference="",
        iban="BE00000000000001",
        seller=seller,
        buyer=buyer,
        lines=[
            Line("1", "Desk", "A1", Decimal(3), "C62", Decimal("33.335"), "S", Decimal(21)),
            Line("2", "Book", "A2", Decimal(2), "C62", Decimal("10.00"), "S", Decimal(6)),
        ],
    )


def test_totals_round_half_up(invoice):
    assert invoice.lines[0].net == Decimal("100.01")  # 100.005 rounds up
    assert invoice.net == Decimal("120.01")
    assert invoice.tax == Decimal("22.20")  # 21.0021 + 1.20
    assert invoice.gross == Decimal("142.21")


@needs_rules
@pytest.mark.parametrize("type_code", ["380", "381"])
def test_good_invoice_and_credit_note_pass(checker, invoice, type_code):
    assert checker.errors(to_ubl(replace(invoice, type_code=type_code))) == []


@needs_rules
@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ({"number": ""}, "BR-02"),
        ({"issue_date": ""}, "BR-03"),
        ({"lines": []}, "BR-16"),
    ],
)
def test_missing_facts_are_reported(checker, invoice, change, rule):
    assert rule in {f.rule for f in checker.errors(to_ubl(replace(invoice, **change)))}


@needs_rules
def test_wrong_total_is_reported(checker, invoice):
    xml = to_ubl(invoice).replace(">142.21<", ">142.22<")
    assert "BR-CO-15" in {f.rule for f in checker.errors(xml)}


@needs_rules
def test_xml_entities_are_refused(checker):
    attack = '<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/hosts">]><a>&x;</a>'
    with pytest.raises(ValueError, match="DOCTYPE"):
        checker.check(attack)
