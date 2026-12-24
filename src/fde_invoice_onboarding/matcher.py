"""Match the columns of a new file: the exact steps that the app and the final test share."""

import json
from pathlib import Path

import numpy as np

from .confidence import Confidence, signals
from .llm import AiProblem, AiUnavailable, LanguageModel
from .matching import KNOWN, Match, match_exact, match_fuzzy, score_table
from .reader import Table
from .sources import ROOT
from .suggest import drop_clashes, suggest

FROZEN = ROOT / "results/frozen_settings.json"


def load_confidence(path: Path = FROZEN) -> Confidence:
    settings = json.loads(path.read_text())
    return Confidence(np.array(settings["weights"]), settings["cutoff"])


def suggest_or_ask(table, model: LanguageModel):
    """One refused or unreadable answer counts as "ask a person" for that file."""
    try:
        return suggest(table, model)
    except AiUnavailable:
        raise
    except AiProblem:
        return [Match(h, []) for h in table.headers], [{"alternatives": []}] * len(table.headers)


def full_system(table: Table, model: LanguageModel, confidence: Confidence):
    """Everything the product does: AI suggestion, calibrated confidence, known names, or ask."""
    guesses, answers = suggest_or_ask(table, model)
    other, scores = match_fuzzy(table, KNOWN, accept=0), score_table(table, KNOWN)
    chance = confidence.probability(signals(table, guesses, scores, KNOWN, other, answers))
    sure = [
        Match(m.header, m.fields if p >= confidence.cutoff else [], float(p), m.part)
        for m, p in zip(guesses, chance, strict=True)
    ]
    return guesses, add_known_names(table, guesses, drop_clashes(sure))


def add_known_names(table: Table, guesses: list[Match], sure: list[Match]) -> list[Match]:
    """Use an exactly known name where the AI was silent or agreed but was unsure."""
    taken = {field for match in sure for field in match.fields}
    result = []
    for guess, match, exact in zip(guesses, sure, match_exact(table), strict=True):
        agrees = not guess.fields or guess.fields == exact.fields
        if not match.fields and exact.fields and agrees and not taken & set(exact.fields):
            match = exact
        result.append(match)
    return result
