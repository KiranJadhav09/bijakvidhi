"""Turn several signals into one probability that a match is right.

This is logistic regression: a weighted sum of the signals, squeezed to 0-1.
"""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from .matching import Match, column_values, name_score, value_score
from .reader import Table


@dataclass
class Confidence:
    weights: np.ndarray
    cutoff: float = 1.01  # above 1 means "always ask"

    def probability(self, signals) -> np.ndarray:
        return expit(with_constant(signals) @ self.weights)


def with_constant(signals) -> np.ndarray:
    signals = np.asarray(signals, dtype=float)
    return np.column_stack([np.ones(len(signals)), signals])


def fit(signals, right, strength: float = 1.0) -> Confidence:
    """Find the weights. `strength` keeps them small, because there is little data."""
    x, y = with_constant(signals), np.asarray(right, dtype=float)

    def loss(weights):
        z = x @ weights
        return np.sum(np.logaddexp(0, z) - y * z) + strength * np.sum(weights[1:] ** 2) / 2

    return Confidence(minimize(loss, np.zeros(x.shape[1])).x)


def choose_cutoff(probability, right, max_wrong: float = 0.01) -> float:
    """The lowest cutoff at which at most `max_wrong` of accepted matches are wrong."""
    probability, right = np.asarray(probability), np.asarray(right, dtype=bool)
    best = 1.01
    for cutoff in np.unique(probability)[::-1]:
        accepted = probability >= cutoff
        if np.mean(~right[accepted]) <= max_wrong:
            best = float(cutoff)
    return best


def signals(
    table: Table,
    matches: list[Match],
    scores: list[dict[str, float]],
    known: dict,
    other: list[Match] | None = None,
    answers: list[dict] | None = None,
) -> list[list[float]]:
    """Evidence for each match. `other` and `answers` are only given when AI is used."""
    rows = []
    for index, match in enumerate(matches):
        fields = match.fields or ["none"]
        field = fields[-1]
        rivals = [s for name, s in scores[index].items() if name not in fields]
        own = scores[index].get(field, 0.0)
        row = [
            name_score(match.header, known.get(field, set())),
            1.0 if len(fields) == 2 else value_score(column_values(table, index), field),
            own - max(rivals),
        ]
        if other is not None:
            row.append(float(other[index].fields == match.fields))
        if answers is not None:
            row.append(float(not answers[index]["alternatives"]))
        rows.append(row)
    return rows
