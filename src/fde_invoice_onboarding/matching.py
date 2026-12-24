"""Two simple ways to match columns to invoice fields. AI must beat these."""

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz.fuzz import ratio
from scipy.optimize import linear_sum_assignment

from .fields import FIELDS, names
from .reader import Table

LANGUAGES = ("en", "de", "fr", "nl")
ACCEPT = 0.80  # below this, ask a person
DATE = r"\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|20\d{6}"
NUMBER = r"-?\d+([.,]\d+)*"
POSTCODE = r"\d{4,5}( [A-Z]{2})?"
PATTERNS = {
    "issue_date": DATE,
    "due_date": DATE,
    "currency": r"[A-Z]{3}|[€$£]",
    "type_code": r"38[01]|.*(invoice|credit).*",
    "iban": r"[A-Z]{2}\d{2}[A-Z0-9 ]{10,30}",
    "tax_rate": r"\d{1,2}([.,]\d+)? ?%?",
    "tax_category": r"[A-Z]{1,2}\d{0,2}",
    "line_id": r"\d{1,4}",
    "exemption_reason": r"(?=(.*[^\W\d_]){5}).*",  # words, not a code such as "S"
    "unit": r"[A-Z0-9]{2,3}|[a-z]{1,8}",
} | {
    field: pattern
    for pattern, fields in {
        NUMBER: ["total_net", "total_tax", "total_gross", "quantity", "unit_price", "line_net"],
        r"[A-Z]{2}[A-Z0-9]{6,13}|\d{8,12}": ["seller_vat", "buyer_vat"],
        POSTCODE: ["seller_postcode", "buyer_postcode"],
        r"[A-Z]{2}|[A-Z][a-z]+": ["seller_country", "buyer_country"],
        r"\D{2,}": ["seller_city", "buyer_city"],
        r"(?=.*[A-Za-z]).{3,}": ["seller_name", "buyer_name", "seller_street", "buyer_street"],
    }.items()
    for field in fields
}


@dataclass
class Match:
    header: str
    fields: list[str]  # empty means "ask a person"
    score: float = 0.0
    part: int | None = None  # 1 or 2 when one field is spread over two columns


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("ß", "ss"))
    return re.sub(r"[^a-z0-9%]", "", text.encode("ascii", "ignore").decode().lower())


KNOWN = {
    field: {plain(n) for language in LANGUAGES for n in names(field, language, locked=False)}
    for field in FIELDS
}


def match_exact(table: Table, known: dict = KNOWN) -> list[Match]:
    """Accept a column only if its name is known and points to one field."""
    matches, taken = [], set()
    for header in table.headers:
        found = [f for f, known_names in known.items() if plain(header) in known_names]
        if len(found) == 1 and found[0] not in taken:
            taken.add(found[0])
            matches.append(Match(header, found, 1.0))
        else:
            matches.append(Match(header, []))
    return matches


def name_score(header: str, known_names: set[str]) -> float:
    """Similarity from 0 to 1 with the closest known name."""
    short = plain(header)
    best = 0.0
    for known in known_names if short else ():
        best = max(best, ratio(short, known))
        if len(short) > 7:  # old systems cut names off, so also compare the start
            best = max(best, ratio(short, known[: len(short)]))
    return best / 100


def value_score(values: list[str], field: str) -> float:
    pattern = PATTERNS.get(field)
    if not pattern or not values:
        return 0.75  # no evidence either way
    return sum(bool(re.fullmatch(pattern, v)) for v in values) / len(values)


def column_values(table: Table, index: int) -> list[str]:
    return [row[index] for row in table.rows if row[index]]


def is_postcode_and_city(values: list[str]) -> bool:
    return bool(values) and all(re.fullmatch(rf"{POSTCODE} [A-Z]\D+", v) for v in values)


def score_table(table: Table, known: dict = KNOWN) -> list[dict[str, float]]:
    """How well each column fits each field, from its name and its values."""
    result = []
    for index, header in enumerate(table.headers):
        values, row = column_values(table, index), {}
        for field in FIELDS:
            fit = value_score(values, field)
            score = 0.7 * name_score(header, known[field]) + 0.3 * fit
            row[field] = score if fit >= 0.5 else score / 2
        result.append(row)
    return result


def match_fuzzy(table: Table, known: dict = KNOWN, accept: float = ACCEPT) -> list[Match]:
    """Score every pair, then choose the best one-to-one matching overall."""
    fields, scores = list(FIELDS), score_table(table, known)
    grid = [[row[f] for f in fields] for row in scores]
    matches = [Match(header, []) for header in table.headers]
    for column, position in zip(*linear_sum_assignment(grid, maximize=True), strict=True):
        field, score = fields[position], grid[column][position]
        chosen = [field]
        if field.endswith("_city") and is_postcode_and_city(column_values(table, column)):
            chosen = [field.replace("city", "postcode"), field]
        matches[column] = Match(table.headers[column], chosen if score >= accept else [], score)
    return matches
