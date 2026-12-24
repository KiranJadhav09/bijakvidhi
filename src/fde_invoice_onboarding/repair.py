"""A draft copy of one file, with the only changes that AI may propose.

Certain repairs (date format, VAT prefix, duplicate rows) are already done by
code in convert.py. What is left needs an understanding of language: which field
an unknown column holds, and which official code a word such as "Stunden" means.
"""

import re
from collections import Counter
from dataclasses import dataclass, field, replace

from .convert import (
    COUNTRIES,
    CURRENCIES,
    REQUIRED,
    TYPES,
    UNITS,
    Draft,
    Style,
    Unclear,
    convert,
    read_value,
)
from .fields import FIELDS
from .matching import Match, column_values, value_score
from .reader import Table
from .rules import RuleChecker
from .suggest import mask
from .ubl import to_ubl

# Codes that a word can be translated to. VAT codes are missing on purpose:
# choosing one is a tax decision, so only a person may do it.
CODES = {
    "unit": set(UNITS),
    "currency": CURRENCIES,
    "type_code": set(TYPES.values()),
    "seller_country": set(COUNTRIES),
    "buyer_country": set(COUNTRIES),
}
UNIT_MEANINGS = ", ".join(f"{code} = {names[0]}" for code, names in UNITS.items())


class NotAllowed(ValueError):
    """The change breaks a safety rule. The message goes back to the agent."""


def looks_like_a_name(value: str) -> bool:
    """False for codes such as X28 and for account numbers. The official rules accept both."""
    letters, digits = sum(map(str.isalpha, value)), sum(map(str.isdigit, value))
    return letters >= 3 and letters > digits


def understood(name: str, word: str) -> bool:
    try:
        read_value(name, word, {}, Style(None, "."))
    except Unclear:
        return False
    return True


@dataclass
class DraftFile:
    table: Table
    mapping: list[Match]
    checker: RuleChecker
    translations: dict[tuple[str, str], str] = field(default_factory=dict)
    changes: list[dict] = field(default_factory=list)  # a person approves these at the end

    def __post_init__(self):
        self.mapping = [replace(m, fields=[*m.fields]) for m in self.mapping]  # never the original

    def translated(self) -> Table:
        rows = [list(row) for row in self.table.rows]
        for index, match in enumerate(self.mapping):
            for row in rows:
                for name in match.fields if len(match.fields) == 1 else ():
                    row[index] = self.translations.get((name, row[index]), row[index])
        return Table(self.table.headers, rows)

    def missing_fields(self) -> list[str]:
        used = {name for match in self.mapping for name in match.fields}
        return [name for name in REQUIRED if name not in used]

    def drafts(self, answers: dict | None = None) -> list[Draft]:
        if "invoice_number" in self.missing_fields():
            return []  # rows cannot be grouped into invoices yet
        return convert(self.translated(), self.mapping, answers)

    def problems(self) -> list[dict]:
        """Open problems, grouped. Cell text is masked except for words that need a code."""
        found = [{"kind": "field has no column", "field": f} for f in self.missing_fields()]
        if found:  # no invoice can be built yet, so list only this and the unknown words
            return found + self.unknown_words()
        groups = Counter()
        for draft in self.drafts():
            for issue in draft.issues:
                if not issue.safe:
                    word = issue.before[:20] if issue.field in CODES else mask(issue.before)
                    groups[issue.kind, issue.field, word] += 1
            if draft.ready:
                xml = to_ubl(draft.invoice)
                groups.update(("official rule", f.rule, "") for f in self.checker.errors(xml))
                if self.checker.structure(xml):
                    groups["wrong structure", "", ""] += 1
        return [
            {"kind": kind, "field": name, "value": value, "times": times}
            for (kind, name, value), times in sorted(groups.items())
        ]

    def unknown_words(self) -> list[dict]:
        table, found = self.translated(), []
        for index, match in enumerate(self.mapping):
            if len(match.fields) == 1 and match.fields[0] in CODES:
                for word in dict.fromkeys(column_values(table, index)):
                    if not understood(match.fields[0], word):
                        found.append(
                            {"kind": "unknown word", "field": match.fields[0], "value": word[:20]}
                        )
        return found

    def finished(self) -> list[Draft]:
        """Invoices with no open question that pass both official checks."""
        result = []
        for draft in self.drafts() if not self.missing_fields() else ():
            if draft.ready:
                xml = to_ubl(draft.invoice)
                if not self.checker.errors(xml) and not self.checker.structure(xml):
                    result.append(draft)
        return result

    # --- The fixed list of changes ---

    def map_column(self, column: int, name: str) -> None:
        if not 0 <= column < len(self.mapping):
            raise NotAllowed("There is no such column.")
        if name not in FIELDS:
            raise NotAllowed("There is no such field.")
        if self.mapping[column].fields:
            raise NotAllowed("This column is already matched. Only a person can change it.")
        if any(name in match.fields for match in self.mapping):
            raise NotAllowed("This field already has a column.")
        values = column_values(self.table, column)
        words = name in CODES and all(re.fullmatch(r"[^\W\d][^\d]{0,19}", v) for v in values)
        if value_score(values, name) < 0.5 and not words:
            raise NotAllowed("The values in this column do not look like this field.")
        if name in ("seller_name", "buyer_name") and not all(map(looks_like_a_name, values)):
            raise NotAllowed("The values in this column are codes, not names. Ask the person.")
        self.mapping[column].fields = [name]
        header = self.table.headers[column]
        self.changes.append({"change": "map column", "column": header, "field": name})

    def translate_word(self, name: str, word: str, code: str) -> None:
        if name not in CODES:
            raise NotAllowed("Words in this field may not be translated. Ask the person.")
        if code not in CODES[name]:
            allowed = UNIT_MEANINGS if name == "unit" else ", ".join(sorted(CODES[name]))
            raise NotAllowed(f"Use one of these codes: {allowed}.")
        values = {
            value
            for index, match in enumerate(self.mapping)
            if match.fields == [name]
            for value in column_values(self.table, index)
        }
        if word not in values:
            raise NotAllowed("This word is not in the file.")
        if understood(name, word):
            raise NotAllowed("This value is already understood and may not be changed.")
        self.translations[name, word] = code
        self.changes.append({"change": "translate word", "field": name, "word": word, "code": code})
