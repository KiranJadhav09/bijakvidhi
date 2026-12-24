"""Compare each AI layer with its simple rival.

`--estimate` counts the text that would be sent and prints a price. It calls nothing.
AI=local uses the free local model. Without it, only the parts that need no AI are scored.
"""

import json
import sys
from collections import Counter

import numpy as np

from .agent import SYSTEM as AGENT_SYSTEM
from .agent import TOOLS, repair, start_message
from .baselines import score, with_rates, without_names
from .confidence import choose_cutoff, fit, signals
from .generate import OUT, load_answer_key
from .knowledge import NOT_COVERED, Knowledge, answer
from .knowledge import SYSTEM as RAG_SYSTEM
from .llm import PRICES, AiProblem, AiUnavailable, LanguageModel, from_environment
from .matching import Match, match_fuzzy, score_table
from .rag_eval import load_questions, score_search
from .reader import read_table
from .repair import DraftFile
from .repair_cases import add_up, load_cases, score_case, score_rivals
from .rules import RuleChecker
from .sources import ROOT
from .suggest import SCHEMA, drop_clashes, question, suggest
from .suggest import SYSTEM as MAP_SYSTEM

RESULT = ROOT / "results/ai_comparison.json"


def customers(split: str) -> list[tuple]:
    """Each customer's table, the right answers, and name lists without their own names."""
    result = []
    for folder in sorted((OUT / split).iterdir()):
        table = read_table((folder / "export.csv").read_bytes(), "export.csv")
        truth = [c["fields"] for c in load_answer_key(split, folder.name)["columns"]]
        result.append((table, truth, without_names(table.headers)))
    return result


def evidence(group: list[tuple], model: LanguageModel | None) -> dict:
    """Collect the best guess, its signals and whether it was right, for every column."""
    found = {"signals": [], "right": [], "matches": [], "truth": []}
    for table, truth, known in group:
        scores = score_table(table, known)
        guesses, other, answers = match_fuzzy(table, known, accept=0), None, None
        if model:
            other = guesses
            guesses, answers = suggest_or_ask(table, model)
        found["signals"] += signals(table, guesses, scores, known, other, answers)
        found["right"] += [
            bool(m.fields) and set(m.fields) == set(t) for m, t in zip(guesses, truth, strict=True)
        ]
        found["matches"].append(guesses)
        found["truth"].append(truth)
    return found


def suggest_or_ask(table, model: LanguageModel):
    """One refused or unreadable answer counts as "ask a person" for that file."""
    try:
        return suggest(table, model)
    except AiUnavailable:
        raise
    except AiProblem:
        return [Match(h, []) for h in table.headers], [{"alternatives": []}] * len(table.headers)


def learn(model: LanguageModel | None):
    """Weights come from the build customers. The cutoff comes from the tune customers."""
    build, tune = evidence(customers("build"), model), evidence(customers("tune"), model)
    guessed = [any(m.fields) for group in build["matches"] for m in group]
    confidence = fit(np.array(build["signals"])[guessed], np.array(build["right"])[guessed])
    chance = confidence.probability(tune["signals"])
    has_guess = np.array([bool(m.fields) for group in tune["matches"] for m in group])
    right = np.array(tune["right"])
    confidence.cutoff = choose_cutoff(chance[has_guess], right[has_guess])
    return confidence, tune, chance, has_guess, right


def compare_mapping(model: LanguageModel | None) -> dict:
    confidence, tune, chance, has_guess, right = learn(model)

    result, position = {}, 0
    totals = {"every guess": None, "only confident guesses": None}
    for matches, truth in zip(tune["matches"], tune["truth"], strict=True):
        part = chance[position : position + len(matches)]
        position += len(matches)
        sure = [
            Match(m.header, m.fields if p >= confidence.cutoff else [], float(p), m.part)
            for m, p in zip(matches, part, strict=True)
        ]
        for name, chosen in (("every guess", matches), ("only confident guesses", sure)):
            count = score(drop_clashes(chosen) if name != "every guess" else chosen, truth)
            totals[name] = count + totals[name] if totals[name] else count
    result = {name: with_rates(count) for name, count in totals.items()}
    result["cutoff"] = round(confidence.cutoff, 3)
    result["calibration"] = calibration(chance[has_guess], right[has_guess])
    result["build customers, each held out"] = check_unseen_customers(model)
    return result


def check_unseen_customers(model: LanguageModel | None) -> dict:
    """Test each build customer with weights and cutoff learned only from the others.

    This is fairer than the tune score, where the cutoff was chosen on the same customers.
    """
    group = customers("build")
    found = [evidence([customer], model) for customer in group]
    total, files_with_mistakes = Counter(), 0
    for i, one in enumerate(found):
        others = [f for j, f in enumerate(found) if j != i]
        rows = [
            (signal, right)
            for f in others
            for signal, right, match in zip(f["signals"], f["right"], f["matches"][0], strict=True)
            if match.fields
        ]
        known_signals, known_right = zip(*rows, strict=True)
        confidence = fit(known_signals, known_right)
        cutoff = choose_cutoff(confidence.probability(known_signals), known_right)
        sure = [
            Match(m.header, m.fields if p >= cutoff else [], float(p), m.part)
            for m, p in zip(one["matches"][0], confidence.probability(one["signals"]), strict=True)
        ]
        count = score(sure, one["truth"][0])
        files_with_mistakes += count["wrong"] > 0
        total += count
    return with_rates(total) | {"customers": len(group), "with_a_mistake": files_with_mistakes}


def calibration(chance: np.ndarray, right: np.ndarray) -> list[dict]:
    """When the tool says 80%, is it right about 80% of the time?"""
    rows = []
    for low, high in ((0, 0.25), (0.25, 0.5), (0.5, 0.75), (0.75, 0.9), (0.9, 1.01)):
        inside = (chance >= low) & (chance < high)
        if inside.any():
            rows.append(
                {
                    "group": f"{low:.0%} to {min(high, 1):.0%}",
                    "columns": int(inside.sum()),
                    "average_confidence": round(float(chance[inside].mean()), 3),
                    "share_right": round(float(right[inside].mean()), 3),
                }
            )
    return rows


def score_answers(knowledge: Knowledge, model: LanguageModel) -> dict:
    result = {"right_source": 0, "wrong_source": 0, "wrongly_refused": 0,
              "rightly_refused": 0, "should_have_refused": 0}  # fmt: skip
    for item in load_questions("tune"):
        try:
            reply = answer(item["question"], knowledge, model)
        except AiUnavailable:
            raise
        except AiProblem:
            reply = NOT_COVERED
        cited = {p.id for p in reply.sources}
        if not item["accepted"]:
            result["should_have_refused" if reply.covered else "rightly_refused"] += 1
        elif not reply.covered:
            result["wrongly_refused"] += 1
        else:
            result["right_source" if cited & item["accepted"] else "wrong_source"] += 1
    return result


def score_agent(
    checker: RuleChecker, knowledge: Knowledge, model: LanguageModel, abroad: bool = False
) -> dict:
    results, runs = [], []
    for case in load_cases("tune", abroad):
        file = DraftFile(case["table"], case["mapping"], checker)
        run = repair(file, model, knowledge)
        if run.unavailable:
            raise AiUnavailable(run.stopped)
        results.append(score_case(case, file))
        runs.append(
            {"file": case["id"], "steps": run.steps, "questions": run.questions,
             "refused": run.refused, "stopped": run.stopped, "summary": run.summary}
        )  # fmt: skip
    folder = ROOT / "data/ai/runs"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"tune{'_two_countries' if abroad else ''}.json").write_text(
        json.dumps(runs, ensure_ascii=False, indent=1)
    )
    return add_up(results) | {
        "steps": sum(len(r["steps"]) for r in runs),
        "changes_blocked_by_safety_rules": sum(r["refused"] for r in runs),
    }


def estimate() -> dict:
    """A price range for one full tuning run. The low and high ends are assumptions."""
    checker, knowledge = RuleChecker(), Knowledge()
    schema = len(json.dumps(SCHEMA))
    calls = {"columns": [], "answers": [], "agent": []}  # (characters sent, low out, high out)
    for table, _, _ in customers("build") + customers("tune"):
        calls["columns"].append((len(MAP_SYSTEM) + schema + len(question(table)), 3000, 9000))
    for item in load_questions("tune"):
        found = knowledge.search(item["question"])
        text = len(RAG_SYSTEM) + 600 + sum(len(p.id) * 2 + len(p.text) for p in found)
        calls["answers"].append((text, 250, 1500))
    for case in load_cases("tune"):
        file = DraftFile(case["table"], case["mapping"], checker)
        first = len(AGENT_SYSTEM) + len(json.dumps(TOOLS)) + len(start_message(file))
        # The whole conversation is sent again at each step, so it keeps growing.
        calls["agent"] += [(first + 900 * step, 250, 1500) for step in range(20)]
    prices = {}
    for model, (price_in, price_out) in PRICES.items():
        prices[model] = {}
        for name, group in calls.items():
            low_group = group if name != "agent" else [c for i, c in enumerate(group) if i % 20 < 5]
            low = sum(c / 4 * price_in + out * price_out for c, out, _ in low_group) / 1e6
            high = sum(c / 2.5 * price_in + out * price_out for c, _, out in group) / 1e6
            prices[model][name] = [round(low, 2), round(high, 2)]
        prices[model]["total"] = [
            round(sum(v[i] for v in prices[model].values()), 2) for i in (0, 1)
        ]
    return {"calls_at_most": {k: len(v) for k, v in calls.items()}, "usd_low_high": prices}


def main() -> None:
    if "--estimate" in sys.argv:
        print(json.dumps(estimate(), indent=1))
        return
    checker, knowledge = RuleChecker(), Knowledge()
    result = {
        "columns": {"without AI": compare_mapping(None)},
        "answers": {"search only": score_search(knowledge, "tune")["both"]},
        "repair": score_rivals("tune", checker),
        "repair, two countries": score_rivals("tune", checker, abroad=True),
    }
    model = from_environment()
    try:
        customers_used = len(customers("build") + customers("tune"))
        evidence(customers("build") + customers("tune"), model)
        seconds = {"per_file_columns": round(model.seconds / customers_used, 1)}
        result["columns"]["with AI"] = compare_mapping(model)
        model.seconds = 0
        result["answers"]["with AI"] = score_answers(knowledge, model)
        seconds["per_question"] = round(model.seconds / len(load_questions("tune")), 1)
        model.seconds = 0
        result["repair"]["agent"] = score_agent(checker, knowledge, model)
        seconds["per_file_repair"] = round(model.seconds / len(load_cases("tune")), 1)
        result["repair, two countries"]["agent"] = score_agent(checker, knowledge, model, True)
        result["model"] = model.model
        result["model_seconds"] = seconds
    except AiUnavailable as problem:
        result["ai"] = f"Not measured: {problem}"
    RESULT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
