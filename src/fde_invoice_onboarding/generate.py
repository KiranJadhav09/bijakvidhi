"""Build invented customers with messy exports and a full answer key.

Item names, units and prices come from official sample invoices. Companies,
VAT numbers and bank accounts are invented and deliberately impossible.
"""

import csv
import hashlib
import json
import os
import random
import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from .fields import EXTRA_COLUMNS, FIELDS, names
from .invoice import Invoice, Line, Party
from .rules import RuleChecker
from .sources import RAW, ROOT
from .ubl import to_ubl

SEED = 20261225
SPLITS = {"build": 15, "tune": 5, "locked": 10, "sealed2": 10}  # sealed2 was added in Phase 6
SEALED = ("locked", "sealed2")
INVOICES_PER_CUSTOMER = 8
OUT = ROOT / "data/customers"
SUMMARY = ROOT / "results/test_data.json"

COUNTRIES = {  # language, standard and reduced VAT rate, cities with postcodes
    "BE": ("nl", 21, 6, [("Gent", "9000"), ("Leuven", "3000"), ("Brugge", "8000")]),
    "DE": ("de", 19, 7, [("Bremen", "28195"), ("Kassel", "34117"), ("Ulm", "89073")]),
    "FR": ("fr", 20, 10, [("Lyon", "69001"), ("Nantes", "44000"), ("Dijon", "21000")]),
    "NL": ("nl", 21, 9, [("Utrecht", "3511 AA"), ("Breda", "4811 AA"), ("Delft", "2611 AA")]),
}
COUNTRY_NAMES = {"BE": "Belgium", "DE": "Germany", "FR": "France", "NL": "Netherlands"}
UNIT_NAMES = {"C62": "pcs", "HUR": "hours", "KGM": "kg", "DAY": "days", "MTR": "metres"}
FIRST = [
    "Amber",
    "Blauw",
    "Cedar",
    "Delta",
    "Ember",
    "Fjord",
    "Granit",
    "Heron",
    "Indigo",
    "Jasper",
]
SECOND = ["Demo Supply", "Demo Trading", "Demo Works", "Demo Services", "Demo Parts"]
DATE_STYLES = ["%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%Y%m%d"]
HEADER_STYLES = {
    "as written": str,
    "upper": str.upper,
    "snake": lambda s: re.sub(r"\W+", "_", s.lower()).strip("_"),
    "short": lambda s: re.sub(r"\W+", "", s)[:10].upper(),  # like old ERP systems
}


def read_items() -> dict[str, list[dict]]:
    """Real-looking items from official samples, split so none is shared."""
    paths = [
        *RAW.glob("en16931/ubl/examples/ubl-tc434-*.xml"),
        *RAW.glob("en16931/test/testfiles/*.xml"),
        *RAW.glob("xrechnung/src/3/test/business-cases/standard/*_ubl.xml"),
    ]
    items = {}
    for path in sorted(paths):
        for line in ET.parse(path).getroot().iterfind("{*}InvoiceLine"):
            name = " ".join((line.findtext("{*}Item/{*}Name") or "").split())
            price = Decimal(line.findtext("{*}Price/{*}PriceAmount") or 0)
            unit = line.find("{*}InvoicedQuantity").get("unitCode")
            if 3 < len(name) < 80 and "[" not in name and 0 < price < 5000:
                unit = unit if unit in UNIT_NAMES else "C62"
                items.setdefault(name, {"name": name, "price": price, "unit": unit})
    pools = {split: [] for split in ("build", "tune", "locked")}
    for name, item in items.items():
        slot = int(hashlib.sha256(name.encode()).hexdigest(), 16) % 30
        split = "build" if slot < 15 else "tune" if slot < 20 else "locked"
        pools[split].append(item)
    return pools | {"sealed2": pools["locked"]}


def make_party(rng, country) -> Party:
    city, postcode = rng.choice(COUNTRIES[country][3])
    return Party(
        name=f"{rng.choice(FIRST)} {rng.choice(SECOND)} {rng.randint(10, 99)}",
        vat=f"{country}000000{rng.randint(1000, 9999)}",
        street=f"Teststraat {rng.randint(1, 200)}",
        city=city,
        postcode=postcode,
        country=country,
    )


def make_invoice(rng, seller, iban, number, items, abroad=False) -> Invoice:
    _, standard, reduced, _ = COUNTRIES[seller.country]
    issued = date(2026, 1, 1) + timedelta(days=rng.randrange(330))
    exempt = rng.random() < 0.1
    buyer_country = seller.country
    if abroad:
        buyer_country = rng.choice([c for c in COUNTRIES if c != seller.country])
    invoice = Invoice(
        number=number,
        issue_date=issued,
        due_date=issued + timedelta(days=rng.choice([14, 30, 60])),
        type_code="381" if rng.random() < 0.12 else "380",
        currency="EUR",
        buyer_reference=f"REF-{rng.randint(100, 999)}",
        order_reference=f"PO{rng.randint(10000, 99999)}",
        iban=iban,
        seller=seller,
        buyer=make_party(rng, buyer_country),
        exemption_reason="Exempt from VAT (test data)" if exempt else "",
    )
    for number_, item in enumerate(rng.sample(items, rng.randint(1, 4)), start=1):
        rate = 0 if exempt else rng.choice([standard, standard, reduced])
        invoice.lines.append(
            Line(
                id=str(number_),
                name=item["name"],
                code=f"A{rng.randint(1000, 9999)}",
                quantity=Decimal(rng.randint(1, 40)),
                unit=item["unit"],
                price=item["price"],
                tax_category="E" if exempt else "S",
                tax_rate=Decimal(rate),
            )
        )
    return invoice


def flatten(invoice: Invoice) -> list[dict]:
    """One row per line, with invoice fields repeated, as most ERPs export."""
    head = {
        "invoice_number": invoice.number,
        "type_code": invoice.type_code,
        "issue_date": invoice.issue_date,
        "due_date": invoice.due_date,
        "currency": invoice.currency,
        "buyer_reference": invoice.buyer_reference,
        "order_reference": invoice.order_reference,
        "iban": invoice.iban,
        "total_net": invoice.net,
        "total_tax": invoice.tax,
        "total_gross": invoice.gross,
        "exemption_reason": invoice.exemption_reason,
    }
    for role in ("seller", "buyer"):
        for key, content in vars(getattr(invoice, role)).items():
            head[f"{role}_{key}"] = content
    return [
        head
        | {
            "line_id": line.id,
            "item_name": line.name,
            "item_code": line.code,
            "quantity": line.quantity,
            "unit": line.unit,
            "unit_price": line.price,
            "line_net": line.net,
            "tax_category": line.tax_category,
            "tax_rate": line.tax_rate,
        }
        for line in invoice.lines
    ]


def as_text(content, style) -> str:
    if isinstance(content, date):
        return content.strftime(style["date"])
    if isinstance(content, Decimal):
        return format(content, "f").replace(".", style["decimal"])
    return str(content)


def add_faults(rng, rows, truth, style) -> list[dict]:
    """Damage one invoice. Record what changed and whether a tool may repair it alone."""
    faults, touched = [], set()

    def change(kind, field, new, repair, line=None):
        if field in touched:
            return
        touched.add(field)
        for number, row in enumerate(rows):
            if line is None or number == line:
                faults.append(
                    {
                        "invoice": truth[0]["invoice_number"],
                        "line": truth[number]["line_id"],
                        "field": field,
                        "kind": kind,
                        "before": row[field],
                        "after": new(row[field]),
                        "repair": repair,
                    }
                )
                row[field] = new(row[field])

    def missing():
        field = rng.choice(["currency", "issue_date", "buyer_name", "buyer_country"])
        change("missing value", field, lambda _: "", "ask")

    def no_prefix():
        field = rng.choice(["seller_vat", "buyer_vat"])
        change("VAT number without country", field, lambda v: v[2:], "safe")

    def other_date():
        day = truth[0]["issue_date"]
        other = "%d/%m/%Y" if style["date"] != "%d/%m/%Y" else "%m/%d/%Y"
        # With a day of 12 or less, nobody can tell day from month (except 03/03).
        repair = "safe" if day.day > 12 or day.day == day.month else "ask"
        change("different date format", "issue_date", lambda _: day.strftime(other), repair)

    def other_decimal():
        swap = str.maketrans(".,", ",.")
        change("different decimal mark", "total_net", lambda v: v.translate(swap), "safe")

    def tax_code():
        line = rng.randrange(len(rows))
        change("unknown tax code", "tax_category", lambda _: "X9", "ask", line)

    def wrong_total():
        wrong = truth[0]["total_gross"] + Decimal(rng.randint(1, 50))
        change("wrong total", "total_gross", lambda _: as_text(wrong, style), "ask")

    def country_name():
        change("country written out", "buyer_country", lambda v: COUNTRY_NAMES[v], "safe")

    def unit_name():
        line = rng.randrange(len(rows))
        change("unit written out", "unit", lambda v: UNIT_NAMES[v], "safe", line)

    kinds = [missing, no_prefix, other_date, other_decimal]
    kinds += [tax_code, wrong_total, country_name, unit_name]
    for damage in rng.sample(kinds, rng.choice([0, 1, 1, 2])):
        damage()
    if rng.random() < 0.1:
        rows.append(dict(rows[-1]))
        faults.append(
            {
                "invoice": truth[0]["invoice_number"],
                "line": truth[-1]["line_id"],
                "field": None,
                "kind": "duplicate row",
                "before": None,
                "after": None,
                "repair": "safe",
            }
        )
    return faults


def make_headers(rng, language, locked, present) -> tuple[list[dict], str]:
    """Choose column names, merges, splits and order. This is the mapping answer key."""
    style = rng.choice(list(HEADER_STYLES))
    columns, used = [], set()

    def add(options, fields, part=None):
        for option in rng.sample(options, len(options)):
            header = HEADER_STYLES[style](option)
            if header not in used:
                break
        else:  # every option is taken, so number it as a spreadsheet would
            count = 2
            while f"{header}{count}" in used:
                count += 1
            header = f"{header}{count}"
        used.add(header)
        columns.append({"header": header, "fields": fields, "part": part})

    merged = set()
    if rng.random() < 0.3:
        merged = {"buyer_postcode", "buyer_city"}
        base = names("buyer_city", language, locked)
        add([f"{n} + PC" for n in base], ["buyer_postcode", "buyer_city"])
    split_number = rng.random() < 0.2
    for field in present:
        if field in merged:
            continue
        options = names(field, language, locked)
        if field == "invoice_number" and split_number:
            add([f"{n} A" for n in options], [field], part=1)
            add([f"{n} B" for n in options], [field], part=2)
        else:
            add(options, [field])
    for extra in rng.sample(EXTRA_COLUMNS[language], rng.randint(1, 4)):
        add([extra], [])
    rng.shuffle(columns)
    return columns, style


def cell(column, row, rng) -> str:
    fields = column["fields"]
    if not fields:
        return f"X{rng.randint(1, 30)}"
    if column["part"]:
        prefix, _, number = row[fields[0]].rpartition("-")
        return prefix if column["part"] == 1 else number
    return " ".join(row[f] for f in fields if row[f])


def make_customer(number, split, items, abroad=False) -> dict:
    """`abroad` puts every buyer in another country. VAT treatment is kept simple."""
    rng = random.Random(f"{SEED}-{number}")
    country = rng.choice(list(COUNTRIES))
    language = rng.choice(["en", COUNTRIES[country][0]])
    decimal = rng.choice([".", ","])
    style = {"date": rng.choice(DATE_STYLES), "decimal": decimal}
    seller = make_party(rng, country)
    iban = f"{country}00{rng.randrange(10**12):012d}"  # "00" is never a valid check number
    first = rng.randint(1, 900)

    optional = ["buyer_reference", "order_reference", "item_code", "line_net", "total_tax"]
    dropped = set(rng.sample(optional, rng.randint(0, 2)))
    present = [f for f in FIELDS if f not in dropped]
    columns, header_style = make_headers(rng, language, split in SEALED, present)

    invoices, rows, clean, faults, truth_rows = [], [], [], [], []
    for offset in range(INVOICES_PER_CUSTOMER):
        invoice = make_invoice(rng, seller, iban, f"INV-2026-{first + offset:04d}", items, abroad)
        truth = flatten(invoice)
        text = [{f: as_text(v, style) for f, v in row.items()} for row in truth]
        clean += [dict(row) for row in text]
        faults += add_faults(rng, text, truth, style)
        invoices.append(invoice)
        rows += text
        truth_rows += truth
    return {
        "id": f"C{number:02d}",
        "delimiter": ";" if decimal == "," else rng.choice([",", ";"]),
        "columns": columns,
        "rows": [[cell(c, row, rng) for c in columns] for row in rows],
        "clean_rows": [[cell(c, row, random.Random(0)) for c in columns] for row in clean],
        "faults": faults,
        "truth": truth_rows,
        "invoices": invoices,
        "about": {"language": language, "headers": header_style, "dropped": sorted(dropped)}
        | style,
    }


def save(customer, folder: Path) -> None:
    folder.mkdir(parents=True)
    with (folder / "export.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, delimiter=customer["delimiter"])
        writer.writerow([c["header"] for c in customer["columns"]])
        writer.writerows(customer["rows"])
    key = {k: customer[k] for k in ("id", "about", "columns", "faults", "truth")}
    text = json.dumps(key, indent=1, default=str, ensure_ascii=False)
    (folder / "answer_key.json").write_text(text + "\n", encoding="utf-8")


def load_answer_key(split: str, customer: str) -> dict:
    """Read an answer key. The locked ones need a deliberate extra step."""
    if split in SEALED and os.environ.get("OPEN_LOCKED_TEST") != "yes":
        raise PermissionError("A sealed test is opened once, after settings are frozen.")
    return json.loads((OUT / split / customer / "answer_key.json").read_text(encoding="utf-8"))


def main() -> None:
    checker, pools = RuleChecker(), read_items()
    if OUT.exists():
        shutil.rmtree(OUT)  # only this program writes here
    summary, number = {"seed": SEED, "splits": {}}, 0
    for split, size in SPLITS.items():
        kinds, valid, total, columns = Counter(), 0, 0, 0
        digest = hashlib.sha256()
        for _ in range(size):
            number += 1
            customer = make_customer(number, split, pools[split])
            folder = OUT / split / customer["id"]
            save(customer, folder)
            for path in sorted(folder.iterdir()):
                digest.update(path.read_bytes())
            kinds.update({f["kind"]: 0 for f in customer["faults"]})
            kinds.update(k for k, _ in {(f["kind"], f["invoice"]) for f in customer["faults"]})
            columns += len(customer["columns"])
            for invoice in customer["invoices"]:
                total += 1
                valid += not checker.errors(to_ubl(invoice))
        summary["splits"][split] = {
            "customers": size,
            "item_names": len(pools[split]),
            "columns": columns,
            "invoices": total,
            "undamaged_invoices_that_pass_the_rules": valid,
            "invoices_with_each_fault": dict(sorted(kinds.items())),
            "sha256": digest.hexdigest(),
        }
    SUMMARY.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
