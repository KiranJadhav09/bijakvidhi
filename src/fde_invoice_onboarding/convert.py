"""Turn mapped rows into invoices. Never guess: ask when a fact is unclear."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from .invoice import Invoice, Line, Party, money
from .matching import Match
from .reader import Table

DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d.%m.%Y", "%d-%m-%Y", "%Y%m%d"]
AMOUNTS = ["total_net", "total_tax", "total_gross", "quantity", "unit_price", "line_net"]
REQUIRED = [
    "invoice_number", "type_code", "issue_date", "due_date", "currency", "iban",
    "seller_name", "seller_vat", "seller_country", "buyer_name", "buyer_country",
    "item_name", "quantity", "unit", "unit_price", "tax_category", "tax_rate",
]  # fmt: skip
LINE_FIELDS = {
    "line_id", "item_name", "item_code", "quantity", "unit",
    "unit_price", "line_net", "tax_category", "tax_rate",
}  # fmt: skip
TYPES = {"380": "380", "381": "381", "invoice": "380", "credit note": "381"}
CURRENCIES = {"EUR", "USD", "GBP", "SEK", "NOK", "DKK", "CHF", "PLN", "CZK", "INR"}
SYMBOLS = {"€": "EUR", "£": "GBP"}  # "$" is used by many countries, so it is not listed
COUNTRIES = {
    "AT": "austria", "BE": "belgium", "BG": "bulgaria", "HR": "croatia", "CY": "cyprus",
    "CZ": "czechia", "DK": "denmark", "EE": "estonia", "FI": "finland", "FR": "france",
    "DE": "germany", "GR": "greece", "HU": "hungary", "IE": "ireland", "IT": "italy",
    "LV": "latvia", "LT": "lithuania", "LU": "luxembourg", "MT": "malta", "NL": "netherlands",
    "PL": "poland", "PT": "portugal", "RO": "romania", "SK": "slovakia", "SI": "slovenia",
    "ES": "spain", "SE": "sweden", "NO": "norway", "CH": "switzerland", "GB": "united kingdom",
    "IN": "india", "US": "united states",
}  # fmt: skip
UNITS = {
    "C62": ["pcs", "pieces", "piece", "pc", "each"], "HUR": ["hours", "hour", "hrs", "h"],
    "KGM": ["kg", "kilogram"], "DAY": ["days", "day"], "MTR": ["metres", "metre", "m"],
    "LTR": ["litres", "litre", "l"], "MON": ["months", "month"], "KWH": ["kwh"],
}  # fmt: skip
USUAL_TERMS = {0, 7, 10, 14, 15, 20, 21, 30, 45, 60, 90}  # days
TAX_CODES = {"S", "Z", "E", "AE", "K", "G", "O"}


@dataclass
class Issue:
    invoice: str
    field: str
    kind: str
    message: str
    before: str = ""
    suggestion: str = ""
    safe: bool = False  # True: only one reading is possible, so a rule may apply it
    line: str = ""
    column: str = ""


@dataclass
class Draft:
    number: str
    invoice: Invoice | None
    issues: list[Issue] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return self.invoice is not None and all(issue.safe for issue in self.issues)


class Unclear(Exception):
    def __init__(self, kind, message, suggestion=""):
        self.kind, self.message, self.suggestion = kind, message, suggestion


@dataclass
class Style:
    """How this file usually writes dates and decimals."""

    date: str | None  # None means day and month cannot be told apart
    decimal: str


def parse_date(text: str, form: str) -> date | None:
    try:
        parsed = datetime.strptime(text, form).date()
    except ValueError:
        return None
    return parsed if 2000 <= parsed.year <= 2100 else None


def find_style(records: list[dict]) -> Style:
    dates = [r[f] for r in records for f in ("issue_date", "due_date") if r.get(f)]
    fits = {form: sum(parse_date(d, form) is not None for d in dates) for form in DATE_FORMATS}
    best = max(fits.values())
    winners = [form for form, count in fits.items() if count == best]
    marks = Counter()
    for record in records:
        for name in AMOUNTS:
            if found := re.fullmatch(r"-?[\d.,]*?([.,])\d{1,2}", record.get(name, "")):
                marks[found[1]] += 1
    decimal = marks.most_common(1)[0][0] if marks else "."
    return Style(winners[0] if len(winners) == 1 else None, decimal)


def read_date(text: str, style: Style) -> tuple[date, bool]:
    """Return the date and whether it was written in the file's usual way."""
    if style.date and (usual := parse_date(text, style.date)):
        return usual, True
    options = {d for form in DATE_FORMATS if (d := parse_date(text, form))}
    if len(options) == 1:
        return options.pop(), style.date is None
    if options:
        choices = " or ".join(d.strftime("%d %B %Y") for d in sorted(options))
        raise Unclear("unclear date", f"“{text}” could mean {choices}. Which is right?")
    raise Unclear("unreadable date", f"“{text}” is not a date I can read.")


def read_number(text: str, style: Style) -> tuple[Decimal, bool]:
    other = "," if style.decimal == "." else "."
    digits = text.replace(" ", "").replace("\u00a0", "")
    grouped = rf"-?\d{{1,3}}(\{other}\d{{3}})+(\{style.decimal}\d+)?"
    if re.fullmatch(rf"-?\d+(\{style.decimal}\d+)?", digits):
        return Decimal(digits.replace(style.decimal, ".")), True
    if re.fullmatch(grouped, digits):
        if style.decimal not in digits and digits.count(other) == 1:
            raise Unclear("unclear number", f"In “{text}”, is “{other}” a decimal mark?")
        return Decimal(digits.replace(other, "").replace(style.decimal, ".")), True
    if re.fullmatch(rf"-?\d+\{other}\d+", digits):
        return Decimal(digits.replace(other, ".")), False
    raise Unclear("unreadable number", f"“{text}” is not a number I can read.")


def read_value(name: str, text: str, record: dict, style: Style):
    """Return (value, usual). `usual` is False when a safe repair was made."""
    lower = text.lower().strip()
    if name in ("issue_date", "due_date"):
        return read_date(text, style)
    if name in AMOUNTS:
        return read_number(text, style)
    if name == "exemption_reason" and len(re.findall(r"[^\W\d_]", text)) < 5:
        raise Unclear("unclear exemption reason", f"“{text}” looks like a code, not a reason.")
    if name == "tax_rate":
        value, _ = read_number(text.rstrip("% "), style)
        if not 0 <= value <= 100:
            raise Unclear("unlikely VAT rate", f"A VAT rate of {text} is not possible.")
        return value, True
    if name == "type_code":
        if lower in TYPES:
            return TYPES[lower], lower == TYPES[lower]
        raise Unclear("unknown document type", f"Is “{text}” an invoice or a credit note?")
    if name == "currency":
        if text in CURRENCIES:
            return text, True
        if text in SYMBOLS:
            return SYMBOLS[text], False
        raise Unclear("unknown currency", f"Which currency code does “{text}” mean?")
    if name.endswith("_country"):
        if text in COUNTRIES:
            return text, True
        for code, full in COUNTRIES.items():
            if lower in (full, code.lower()):
                return code, False
        raise Unclear("unknown country", f"Which country does “{text}” mean?")
    if name == "unit":
        if text in UNITS:
            return text, True
        for code, words in UNITS.items():
            if lower in words or text.upper() == code:
                return code, False
        raise Unclear("unknown unit", f"What unit does “{text}” mean?")
    if name == "tax_category":
        if text in TAX_CODES:
            return text, True
        raise Unclear("unknown tax code", f"What VAT treatment does the code “{text}” mean?")
    if name.endswith("_vat"):
        number = re.sub(r"[ .-]", "", text).upper()
        if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{2,13}", number):
            return number, True
        country = record.get(name.replace("_vat", "_country"), "")
        if re.fullmatch(r"\d{8,12}", number) and country:
            code, _ = read_value("seller_country", country, record, style)
            return code + number, False
        raise Unclear("unclear VAT number", f"“{text}” has no country code. Which country?")
    return text, True


def to_records(table: Table, mapping: list[Match]) -> tuple[list[dict], dict[str, str]]:
    """Give each row invoice field names. Join and split columns where needed."""
    used, columns = defaultdict(list), {}
    for index, match in enumerate(mapping):
        for name in match.fields:
            used[name].append((match.part or 0, index, match))
            columns[name] = match.header
    for name, sources in used.items():
        if len(sources) > 1 and sorted(part for part, *_ in sources) != [1, 2]:
            raise ValueError(f"Two columns are mapped to {name}")
    records = []
    for row in table.rows:
        record = {}
        for name, sources in used.items():
            texts = [row[index] for _, index, _ in sorted(sources, key=lambda s: s[0])]
            text = "-".join(t for t in texts if t)
            if len(sources[0][2].fields) == 2:  # postcode and city in one cell
                found = re.fullmatch(r"(\d{4,5}(?: [A-Z]{2})?) (.+)", text)
                text = found[1 if name.endswith("postcode") else 2] if found else ""
            record[name] = text
        records.append(record)
    return records, columns


def convert(table: Table, mapping: list[Match], answers: dict | None = None) -> list[Draft]:
    """`answers` holds a person's decisions: {(invoice, field, line): text}."""
    answers = answers or {}
    records, columns = to_records(table, mapping)
    style = find_style(records)
    groups = defaultdict(list)
    for record in records:
        groups[record.get("invoice_number", "")].append(record)
    drafts = [build(n, rows, style, columns, answers) for n, rows in groups.items()]
    check_payment_terms(drafts, style, columns, answers)
    return drafts


def build(number, rows, style, columns, answers) -> Draft:
    draft = Draft(number, None)

    def report(name, kind, message, **extra):
        draft.issues.append(
            Issue(number, name, kind, message, column=columns.get(name, ""), **extra)
        )

    unique = list({tuple(r.items()): r for r in rows}.values())
    if len(unique) < len(rows):
        extra = len(rows) - len(unique)
        report("", "duplicate row", f"{extra} identical row(s) will be left out.", safe=True)
    ids = [r.get("line_id", "") for r in unique]
    for repeated in sorted({i for i in ids if i and ids.count(i) > 1}):
        report("line_id", "repeated line", f"Line {repeated} appears twice with different values.")

    def read(name, record, line=""):
        text = answers.get((number, name, line), record.get(name, ""))
        if not text:
            if name in REQUIRED:
                label = name.replace("_", " ")
                report(name, "missing value", f"The {label} is missing. What is it?", line=line)
            return None
        try:
            value, usual = read_value(name, text, record, style)
        except Unclear as problem:
            report(name, problem.kind, problem.message, before=text, line=line)
            return None
        if not usual:
            report(
                name, "repaired format", f"“{text}” will be written as {value}.",
                before=text, suggestion=str(value), safe=True, line=line,
            )  # fmt: skip
        return value

    head = {}
    for name in [f for f in dict.fromkeys([*REQUIRED, *columns]) if f not in LINE_FIELDS]:
        texts = {r.get(name, "") for r in unique}
        if len(texts) > 1 and (number, name, "") not in answers:
            shown = ", ".join(f"“{t}”" for t in sorted(texts))
            report(name, "values disagree", f"This invoice has several values: {shown}.")
        head[name] = read(name, unique[0])

    lines, stated = [], []
    for position, record in enumerate(unique, start=1):
        line = record.get("line_id") or str(position)
        values = {name: read(name, record, line) for name in LINE_FIELDS - {"line_id"}}
        stated.append((line, values["line_net"]))
        lines.append((line, values))
    for role in ("seller", "buyer"):
        vat, country = head.get(f"{role}_vat"), head.get(f"{role}_country")
        expected = "EL" if country == "GR" else country  # Greek VAT numbers start with EL
        answered = (number, f"{role}_country", "") in answers
        if vat and country and vat[:2] != expected and not answered:
            message = (
                f"The {role}'s country is {country}, but the VAT number starts with {vat[:2]}."
            )
            report(
                f"{role}_country",
                "country and VAT number disagree",
                f"{message} Which country is right?",
                before=country,
            )
    if any(not issue.safe for issue in draft.issues):
        return draft

    def party(role):
        parts = ("name", "vat", "street", "city", "postcode", "country")
        return Party(*(head.get(f"{role}_{part}") or "" for part in parts))

    invoice = Invoice(
        number=number,
        seller=party("seller"),
        buyer=party("buyer"),
        lines=[
            Line(
                id=line,
                name=v["item_name"],
                code=v["item_code"] or "",
                quantity=v["quantity"],
                unit=v["unit"],
                price=v["unit_price"],
                tax_category=v["tax_category"],
                tax_rate=v["tax_rate"],
            )
            for line, v in lines
        ],
        **{k: head[k] for k in ("issue_date", "due_date", "type_code", "currency", "iban")},
        **{
            k: head.get(k) or "" for k in ("buyer_reference", "order_reference", "exemption_reason")
        },
    )
    if any(v["tax_category"] == "E" for _, v in lines) and not invoice.exemption_reason:
        report("exemption_reason", "missing value", "Why is this invoice exempt from VAT?")

    def compare(name, given, calculated, line=""):
        if given is not None and money(given) != calculated:
            message = (
                f"The file says {given}, but the lines add up to {calculated}. Which is right?"
            )
            report(name, "wrong total", message, before=str(given), suggestion=str(calculated),
                   line=line)  # fmt: skip

    for (line, given), built in zip(stated, invoice.lines, strict=True):
        compare("line_net", given, built.net, line)
    compare("total_net", head.get("total_net"), invoice.net)
    compare("total_tax", head.get("total_tax"), invoice.tax)
    compare("total_gross", head.get("total_gross"), invoice.gross)
    draft.invoice = invoice
    return draft


def check_payment_terms(drafts, style, columns, answers) -> None:
    """Catch a swapped day and month, such as 05/08, that still reads as a real date.

    The payment term (days from issue to due date) is the only clue, so ask
    whenever the swapped date would also give a normal term.
    """
    built = [d for d in drafts if d.invoice]
    terms = Counter((d.invoice.due_date - d.invoice.issue_date).days for d in built)
    normal = USUAL_TERMS | {days for days, count in terms.items() if days >= 0 and count > 1}
    slashes = style.date in ("%d/%m/%Y", "%m/%d/%Y")
    for draft in built:
        issued, due = draft.invoice.issue_date, draft.invoice.due_date
        if (draft.number, "issue_date", "") in answers:
            continue
        message = ""
        if due < issued:
            message = f"It is due on {due}, before it was issued on {issued}. Which date is wrong?"
        elif slashes and issued.day <= 12 and issued.day != issued.month:
            swapped = issued.replace(month=issued.day, day=issued.month)
            if (due - swapped).days in normal:
                message = f"Is this {issued:%d %B %Y} or {swapped:%d %B %Y}?"
        if message:
            draft.issues.append(
                Issue(
                    draft.number,
                    "issue_date",
                    "unlikely date",
                    message,
                    before=str(issued),
                    column=columns.get("issue_date", ""),
                )
            )
