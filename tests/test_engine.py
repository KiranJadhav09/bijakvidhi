import io
import zipfile
from collections import defaultdict
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import Workbook

from fde_invoice_onboarding.baselines import right_mapping, same_facts
from fde_invoice_onboarding.convert import (
    Style,
    Unclear,
    convert,
    read_date,
    read_number,
    read_value,
)
from fde_invoice_onboarding.explain import explain
from fde_invoice_onboarding.fields import FIELDS
from fde_invoice_onboarding.generate import make_customer, read_items
from fde_invoice_onboarding.matching import Match, match_exact, match_fuzzy
from fde_invoice_onboarding.reader import FileProblem, Table, read_table
from fde_invoice_onboarding.rules import RULES, RuleChecker
from fde_invoice_onboarding.sources import RAW
from fde_invoice_onboarding.ubl import to_ubl

needs_data = pytest.mark.skipif(
    not (RULES.exists() and (RAW / "ubl-xsd").exists()), reason="run `make data` first"
)
FRESH = range(1000, 1200)  # customers that belong to no split and were never looked at


@pytest.fixture(scope="module")
def checker():
    return RuleChecker()


@pytest.fixture(scope="module")
def customers():
    items = read_items()["build"]
    return [make_customer(number, "build", items) for number in FRESH]


def drafts_for(customer, rows, answers=None):
    headers = [c["header"] for c in customer["columns"]]
    return convert(Table(headers, customer[rows]), right_mapping(customer), answers)


def truth_for(customer, number):
    return [t for t in customer["truth"] if t["invoice_number"] == number]


# --- Reading files ---


def test_csv_and_excel_give_the_same_table():
    book = Workbook()
    book.active.append(["Invoice No", "Date", "Qty"])
    book.active.append(["007", date(2026, 5, 4), 3])
    file = io.BytesIO()
    book.save(file)
    csv = b"\xef\xbb\xbfInvoice No;Date;Qty\r\n007;2026-05-04;3\r\n"
    assert read_table(file.getvalue(), "a.xlsx") == read_table(csv, "a.csv")


def test_old_windows_file_is_read():
    assert read_table("Währung,Ort\nEUR,Köln\n".encode("cp1252"), "a.csv").rows == [["EUR", "Köln"]]


@pytest.mark.parametrize(
    ("content", "name", "message"),
    [
        (b"", "a.csv", "header row"),
        (b"a,a\n1,2", "a.csv", "own name"),
        (b"a,b\n1,2,3", "a.csv", "Row 2"),
        (b"a,b\n1,2", "a.pdf", "csv or .xlsx"),
        (b"not excel", "a.xlsx", "could not be read"),
        (b"a" * 5_000_001, "a.csv", "5 MB"),
    ],
)
def test_bad_files_are_refused(content, name, message):
    with pytest.raises(FileProblem, match=message):
        read_table(content, name)


def test_zip_bomb_is_refused():
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("big.xml", b"0" * 51_000_000)
    with pytest.raises(FileProblem, match="too large"):
        read_table(file.getvalue(), "a.xlsx")


# --- Reading values: ask when there are two meanings ---


@pytest.mark.parametrize(
    ("text", "mark", "expected"),
    [("1.234,50", ",", "1234.50"), ("1,234.50", ".", "1234.50"), ("-5", ".", "-5"),
     ("12,5", ".", "12.5"), ("1 234,5", ",", "1234.5")],
)  # fmt: skip
def test_numbers(text, mark, expected):
    assert read_number(text, Style(None, mark))[0] == Decimal(expected)


@pytest.mark.parametrize("text", ["1,234", "abc", "1.2.3,4,5", "", "NaN", "1e5"])
def test_unclear_numbers_are_not_guessed(text):
    with pytest.raises(Unclear):
        read_number(text, Style(None, "."))


def test_dates():
    assert read_date("23/02/2026", Style("%Y-%m-%d", "."))[0] == date(2026, 2, 23)
    for text in ("05/08/2026", "31/02/2026", "soon"):
        with pytest.raises(Unclear):
            read_date(text, Style("%Y-%m-%d", "."))


# --- Whole path ---


@needs_data
def test_round_trip_gives_the_same_valid_invoice(customers, checker):
    kinds, rates, questions, total = set(), set(), 0, 0
    for customer in customers:
        dates = {}
        for draft in drafts_for(customer, "clean_rows"):
            total += 1
            if not draft.ready:  # the only question allowed on a clean file: day or month first?
                questions += 1
                assert {i.kind for i in draft.issues} == {"unlikely date"}, draft.issues
                issued = truth_for(customer, draft.number)[0]["issue_date"]
                dates[draft.number, "issue_date", ""] = issued.isoformat()
        for draft in drafts_for(customer, "clean_rows", dates):
            assert draft.ready, (customer["id"], draft.issues)
            truth = truth_for(customer, draft.number)
            assert same_facts(draft.invoice, truth, customer["about"]["dropped"])
            xml = to_ubl(draft.invoice)
            assert not checker.errors(xml) and not checker.structure(xml)
            kinds.add(draft.invoice.type_code)
            rates.add(len(draft.invoice.taxes()))
    assert questions / total < 0.02
    assert kinds == {"380", "381"} and max(rates) > 1  # credit notes and mixed VAT rates


@needs_data
def test_every_fault_is_repaired_or_sent_to_a_person(customers):
    seen = defaultdict(int)
    for customer in customers:
        faults = defaultdict(list)
        for fault in customer["faults"]:
            faults[fault["invoice"]].append(fault)
            seen[fault["kind"], fault["repair"]] += 1
        for draft in drafts_for(customer, "rows"):
            known = faults[draft.number]
            if any(f["repair"] == "ask" for f in known):
                assert not draft.ready, (customer["id"], known)
            else:
                asked = {i.kind for i in draft.issues if not i.safe}
                assert asked <= {"unlikely date"}, (customer["id"], known, draft.issues)
                truth = truth_for(customer, draft.number)
                assert same_facts(draft.invoice, truth, customer["about"]["dropped"])
    assert len({kind for kind, _ in seen}) == 9


@needs_data
def test_a_persons_answer_finishes_the_invoice(customers):
    customer = next(
        c for c in customers if any(f["kind"] == "unknown tax code" for f in c["faults"])
    )
    fault = next(f for f in customer["faults"] if f["kind"] == "unknown tax code")
    headers = [c["header"] for c in customer["columns"]]
    table, mapping = Table(headers, customer["rows"]), right_mapping(customer)
    answers = {(f["invoice"], f["field"], f["line"]): f["before"] for f in customer["faults"]}
    before = next(d for d in convert(table, mapping) if d.number == fault["invoice"])
    after = next(d for d in convert(table, mapping, answers) if d.number == fault["invoice"])
    assert not before.ready
    assert not any(i.kind == "unknown tax code" for i in after.issues)


def test_swapped_day_and_month_is_questioned():
    """Both readings give a normal payment term, so only a person can know."""
    names = ["invoice_number", "issue_date", "due_date"]
    rows = [["1", "23/02/2026", "25/03/2026"], ["2", "09/08/2026", "08/10/2026"]]
    fixed = {
        "type_code": "380", "currency": "EUR", "iban": "BE00", "seller_name": "Demo A",
        "seller_vat": "BE0000001234", "seller_country": "BE", "buyer_name": "Demo B",
        "buyer_country": "BE", "item_name": "Desk", "quantity": "1", "unit": "C62",
        "unit_price": "10.50", "tax_category": "S", "tax_rate": "21",
    }  # fmt: skip
    table = Table([*names, *fixed], [[*row, *fixed.values()] for row in rows])
    mapping = [Match(name, [name]) for name in table.headers]
    clear, swapped = convert(table, mapping)
    assert clear.ready
    assert [i.kind for i in swapped.issues] == ["unlikely date"]


@needs_data
def test_swapped_countries_are_questioned():
    """The official rules accept swapped countries, so this check must catch them."""
    customer = make_customer(3000, "build", read_items()["build"], abroad=True)
    mapping = right_mapping(customer)
    for match in mapping:
        swap = {"seller_country": "buyer_country", "buyer_country": "seller_country"}
        match.fields = [swap.get(name, name) for name in match.fields]
    table = Table([c["header"] for c in customer["columns"]], customer["clean_rows"])
    for draft in convert(table, mapping):
        assert "country and VAT number disagree" in {i.kind for i in draft.issues}


# --- Matching ---


def test_exact_and_fuzzy_matching():
    table = Table(["Invoice No", "Curency", "Shoe size"], [["INV-1", "EUR", "42"]])
    assert [m.fields for m in match_exact(table)] == [["invoice_number"], [], []]
    assert [m.fields for m in match_fuzzy(table)] == [["invoice_number"], ["currency"], []]


def test_values_can_veto_a_good_name():
    assert match_fuzzy(Table(["Due Date"], [["blue"], ["green"]]))[0].fields == []


def test_two_columns_for_one_field_are_refused():
    mapping = [Match("A", ["currency"]), Match("B", ["currency"])]
    with pytest.raises(ValueError, match="Two columns"):
        convert(Table(["A", "B"], [["EUR", "EUR"]]), mapping)


# --- Explanations and structure ---


@needs_data
def test_rule_failure_points_to_the_column(customers, checker):
    customer = customers[0]
    invoice = customer["invoices"][0]
    broken = to_ubl(replace(invoice, buyer=replace(invoice.buyer, name="")))
    mapping = right_mapping(customer)
    found = [explain(f, mapping) for f in checker.errors(broken)]
    column = next(m.header for m in mapping if "buyer_name" in m.fields)
    assert any(e.rule == "BR-07" and e.columns == [column] for e in found), found
    assert set().union(*(e.fields for e in found)) <= set(FIELDS)


@needs_data
def test_structure_check_catches_wrong_order(customers, checker):
    xml = to_ubl(customers[0]["invoices"][0])
    assert checker.structure(xml) == []
    moved = xml.replace("cbc:IssueDate", "cbc:IssueDay")
    assert checker.structure(moved)


def test_a_code_is_not_an_exemption_reason():
    with pytest.raises(Unclear, match="looks like a code"):
        read_value("exemption_reason", "S", {}, Style(None, "."))
    assert read_value("exemption_reason", "Exempt from VAT", {}, Style(None, "."))[1]
    table = Table(["Tax Note"], [["S"], ["E"]])
    assert match_fuzzy(table, accept=0.5)[0].fields != ["exemption_reason"]
