"""Turn an official rule failure into a plain sentence and a column to look at."""

import re
from dataclasses import dataclass

from .fields import FIELDS
from .matching import Match
from .rules import Failure

BY_TERM = {term: name for name, (_, term, _) in FIELDS.items()}
PLAIN = {
    "BR-02": "The invoice has no number.",
    "BR-03": "The invoice has no issue date.",
    "BR-05": "The invoice has no currency.",
    "BR-06": "The seller's name is missing.",
    "BR-07": "The buyer's name is missing.",
    "BR-09": "The seller's country is missing.",
    "BR-11": "The buyer's country is missing.",
    "BR-16": "The invoice has no lines.",
    "BR-CO-09": "A VAT number must start with a two-letter country code, such as BE.",
    "BR-CO-10": "The line amounts do not add up to the net total.",
    "BR-CO-15": "The net total plus VAT does not equal the total to pay.",
    "BR-CO-25": "There is an amount to pay but no due date or payment terms.",
    "BR-E-10": "An exempt invoice must say why no VAT is charged.",
    "BR-S-02": "An invoice with VAT needs the seller's VAT number.",
}


@dataclass
class Explanation:
    rule: str
    text: str
    fields: list[str]
    columns: list[str]


def explain(failure: Failure, mapping: list[Match]) -> Explanation:
    terms = dict.fromkeys(re.findall(r"BT-\d+", failure.message))
    fields = [BY_TERM[t] for t in terms if t in BY_TERM]
    official = re.sub(r"^\[[^\]]+\]\s*-?\s*", "", failure.message)
    official = re.sub(r"\s*\((BT|BG)-[^)]*\)", "", official)
    columns = [m.header for m in mapping if set(m.fields) & set(fields)]
    return Explanation(failure.rule, PLAIN.get(failure.rule, official), fields, columns)
