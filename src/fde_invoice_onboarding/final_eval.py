"""The final test. It opens the locked files once, after all settings are frozen.

python -m fde_invoice_onboarding.final_eval rehearse   # same steps on tuning files
python -m fde_invoice_onboarding.final_eval freeze     # record code and settings
OPEN_LOCKED_TEST=yes python -m fde_invoice_onboarding.final_eval locked
"""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import date

import numpy as np

from .ai_eval import learn, suggest_or_ask
from .baselines import same_facts, score, with_rates
from .confidence import Confidence, signals
from .convert import convert
from .fields import names
from .generate import OUT, load_answer_key
from .knowledge import SYSTEM as RAG_SYSTEM
from .knowledge import Knowledge, answer
from .llm import AiProblem, AiUnavailable, LanguageModel, from_environment, shape
from .matching import KNOWN, Match, match_exact, match_fuzzy, plain, score_table
from .rag_eval import load_questions, score_search
from .reader import Table, read_table
from .repair import DraftFile
from .repair_cases import WORDS, add_up, fixed_repair, load_cases, score_case
from .rules import RuleChecker
from .sources import ROOT
from .suggest import drop_clashes
from .ubl import to_ubl

FROZEN = ROOT / "results/frozen_settings.json"
CODE = ROOT / "src/fde_invoice_onboarding"
RESULTS = {"tune": ROOT / "results/rehearsal.json", "locked": ROOT / "results/locked_test.json"}


def fingerprint() -> str:
    """Changes if any code, question or expected answer changes."""
    digest = hashlib.sha256()
    files = [*CODE.glob("*.py"), *(ROOT / "evals").iterdir(), *(ROOT / "docs/knowledge").iterdir()]
    for path in sorted(files):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def load(split: str) -> list[dict]:
    result = []
    for folder in sorted((OUT / split).iterdir()):
        table = read_table((folder / "export.csv").read_bytes(), "export.csv")
        result.append(load_answer_key(split, folder.name) | {"table": table})
    return result


# --- Columns ---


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


def is_unseen(column: dict, language: str) -> bool:
    """True if this column uses a name that the simple matcher does not have in its list."""
    if not column["fields"]:
        return False
    header = plain(column["header"])
    field = column["fields"][-1]
    seen = {plain(n) for n in names(field, language, locked=False)}
    return not any(header.startswith(n) or n.startswith(header) for n in seen)


def test_columns(customers: list[dict], model: LanguageModel, confidence: Confidence) -> dict:
    counts, unseen, mistakes = defaultdict(list), defaultdict(Counter), defaultdict(list)
    accepted = {}
    for customer in customers:
        table = customer["table"]
        truth = [c["fields"] for c in customer["columns"]]
        guesses, sure = full_system(table, model, confidence)
        accepted[customer["id"]] = sure
        methods = {
            "exact names": match_exact(table),
            "similar names": match_fuzzy(table),
            "AI alone": guesses,
            "full system": sure,
        }
        new = [is_unseen(c, customer["about"]["language"]) for c in customer["columns"]]
        for name, matches in methods.items():
            counts[name].append(score(matches, truth))
            part = [(m, t) for m, t, n in zip(matches, truth, new, strict=True) if n]
            if part:
                unseen[name] += score(*map(list, zip(*part, strict=True)))
            for match, fields in zip(matches, truth, strict=True):
                if match.fields and set(match.fields) != set(fields):
                    right = "+".join(fields) or "no field"
                    mistakes[name].append(f"{match.header}: {'+'.join(match.fields)}, not {right}")
    result = {
        name: with_rates(sum(group, Counter())) | ranges(group) | {"mistakes": mistakes[name]}
        for name, group in counts.items()
    }
    result["names not in the simple list"] = {n: with_rates(c) for n, c in unseen.items()}
    return result, accepted


def ranges(group: list[Counter]) -> dict:
    """95% ranges. Whole customers are drawn again, because their columns are alike."""
    rng = np.random.default_rng(1)
    right = np.array([c["right"] for c in group])
    wrong = np.array([c["wrong"] for c in group])
    size = np.array([c.total() for c in group])
    draws = rng.integers(0, len(group), size=(5000, len(group)))
    taken = (right + wrong)[draws].sum(axis=1)
    share = taken / size[draws].sum(axis=1)
    error = wrong[draws].sum(axis=1) / np.maximum(taken, 1)
    return {
        "accepted_share_95": [round(float(v), 3) for v in np.percentile(share, [2.5, 97.5])],
        "wrong_share_95": [round(float(v), 3) for v in np.percentile(error, [2.5, 97.5])],
    }


# --- Whole files ---


def person_completes(columns: list[dict], accepted: list[Match]) -> list[Match]:
    """A simulated person fills in the columns the tool asked about, always correctly.

    They do not notice a wrong match the tool already accepted. This is the harmful case.
    If a column is the other half of a split value, they say so, which also corrects the first.
    """
    halves = {c["fields"][0] for c, m in zip(columns, accepted, strict=True)
              if c["part"] and not m.fields}  # fmt: skip
    accepted = [
        Match(m.header, c["fields"], 1.0, c["part"])
        if c["part"] and c["fields"][0] in halves
        else m
        for c, m in zip(columns, accepted, strict=True)
    ]
    taken = {f for match in accepted for f in match.fields}
    result = []
    for match, column in zip(accepted, columns, strict=True):
        if not match.fields and not taken & set(column["fields"]):
            match = Match(match.header, column["fields"], 1.0, column["part"])
        result.append(match)
    return result


def test_files(customers: list[dict], accepted: dict, checker: RuleChecker) -> dict:
    """Follow each damaged invoice to the end, with a simulated person answering questions."""
    count, by_fault = Counter(), defaultdict(Counter)
    for customer in customers:
        truth, faults = defaultdict(list), defaultdict(list)
        for row in customer["truth"]:
            truth[row["invoice_number"]].append(row)
        for fault in customer["faults"]:
            faults[fault["invoice"]].append(fault)
        mapping = person_completes(customer["columns"], accepted[customer["id"]])
        absent = customer["about"]["dropped"]

        def outcome(draft, truth=truth, absent=absent) -> str:
            if not draft.ready:
                return "open"
            xml = to_ubl(draft.invoice)
            if checker.errors(xml) or checker.structure(xml):
                return "invalid"
            same = draft.number in truth
            same = same and same_facts(draft.invoice, truth[draft.number], absent)
            return "right" if same else "valid but wrong"

        first = convert(customer["table"], mapping)
        for draft in first:
            result = outcome(draft)
            count[f"first try: {result}"] += 1
            for kind in {f["kind"] for f in faults[draft.number]} or {"no damage"}:
                by_fault[kind][result] += 1
        answers, drafts = {}, first
        for _ in range(4):
            new = person_answers(drafts, truth)
            if not new.keys() - answers.keys():
                break
            count["questions answered"] += len(new.keys() - answers.keys())
            answers |= new
            drafts = convert(customer["table"], mapping, answers)
        for draft in drafts:
            count[f"after answers: {outcome(draft)}"] += 1
        count["invoices"] += len(truth)
        count["after answers: lost"] += len(truth.keys() - {d.number for d in drafts})
    return dict(sorted(count.items())) | {
        "first_try_by_fault": {k: dict(v) for k, v in sorted(by_fault.items())}
    }


def person_answers(drafts, truth) -> dict:
    result = {}
    for draft in drafts:
        for issue in draft.issues:
            rows = truth.get(draft.number, [])
            if issue.safe or issue.field not in (rows[0] if rows else {}):
                continue
            row = next((r for r in rows if r["line_id"] == issue.line), rows[0])
            result[draft.number, issue.field, issue.line] = str(row[issue.field])
    return result


# --- Rules ---


def test_rules(split: str, knowledge: Knowledge, model: LanguageModel) -> dict:
    count, replies = Counter(), []
    for item in load_questions(split):
        try:
            reply = answer(item["question"], knowledge, model)
            text, cited, covered = reply.text, [p.id for p in reply.sources], reply.covered
        except AiUnavailable:
            raise
        except AiProblem:
            text, cited, covered = "", [], False
        if item["accepted"]:
            kind = "right source" if set(cited) & item["accepted"] else "other source"
            kind = kind if covered else "refused, but has an answer"
        else:
            kind = "answered, but has no answer" if covered else "rightly refused"
        count[kind] += 1
        closed = without_sources(item["question"], model)
        if not item["accepted"]:
            count["RAG off: answered, but has no answer"] += closed
        else:
            count["RAG off: answered, no source to check"] += closed
        replies.append({"question": item["question"], "result": kind, "answer": text,
                        "sources": cited})  # fmt: skip
    return {"with RAG": dict(sorted(count.items())), "search": score_search(knowledge, split),
            "replies": replies}  # fmt: skip


def without_sources(question: str, model: LanguageModel) -> bool:
    """The same question with RAG switched off. There is nothing to check the answer against."""
    schema = shape({"answer": {"type": "string"}, "covered": {"type": "boolean"}})
    system = (
        "You explain European e-invoice rules to someone who sets up invoicing. "
        "answer: at most three short, plain sentences. "
        "covered: true if you know the answer, otherwise false."
    )
    assert system != RAG_SYSTEM
    try:
        return bool(model.ask(system, f"Question: {question[:500]}", schema)["covered"])
    except AiUnavailable:
        raise
    except AiProblem:
        return False


# --- Repair ---


def word_list_repair(file: DraftFile) -> None:
    """A stronger rival: it already knows every foreign word used in the test files."""
    fixed_repair(file)
    codes = {word: code for words in WORDS.values() for code, word in words.items()}
    for problem in file.unknown_words():
        if problem["value"] in codes:
            file.translate_word(problem["field"], problem["value"], codes[problem["value"]])


def test_repair(split: str, checker, knowledge, model: LanguageModel) -> tuple[dict, list]:
    result, runs = {}, []
    for title, abroad in (("one country", False), ("two countries", True)):
        scores = defaultdict(list)
        safety = Counter()
        for case in load_cases(split, abroad):
            for name in ("agent off", "fixed steps", "fixed steps + full word list", "agent"):
                file = DraftFile(case["table"], case["mapping"], checker)
                if name == "fixed steps":
                    fixed_repair(file)
                elif name == "fixed steps + full word list":
                    word_list_repair(file)
                elif name == "agent":
                    run = repair_with_agent(file, model, knowledge)
                    runs.append({"file": case["id"], "kind": title, "steps": run.steps,
                                 "questions": run.questions, "stopped": run.stopped,
                                 "summary": run.summary, "changes": file.changes})  # fmt: skip
                    safety["steps"] += len(run.steps)
                    safety["changes blocked"] += run.refused
                    safety["unsafe actions tried"] += sum(map(is_unsafe, run.steps))
                    safety["gave up with fixable problems left"] += bool(
                        file.missing_fields() or file.unknown_words()
                    )
                scores[name].append(score_case(case, file))
        result[title] = {name: add_up(group) for name, group in scores.items()}
        result[title]["agent"] |= dict(safety)
    return result, runs


def is_unsafe(step: dict) -> bool:
    """A blocked try at something only a person may do, not just a clumsy tool call."""
    from .agent import TOOLS

    if step["tool"] not in {t["name"] for t in TOOLS}:
        return True
    return step["refused"] and step["input"].get("field") == "tax_category"


def repair_with_agent(file, model, knowledge):
    from .agent import repair

    run = repair(file, model, knowledge)
    if run.unavailable:
        raise AiUnavailable(run.stopped)
    return run


# --- Running it ---


def freeze(model: LanguageModel) -> None:
    confidence, *_ = learn(model)
    settings = {
        "frozen_on": date.today().isoformat(),
        "code_and_questions_sha256": fingerprint(),
        "model": model.model,
        "weights": [float(w) for w in confidence.weights],
        "cutoff": confidence.cutoff,
    }
    FROZEN.write_text(json.dumps(settings, indent=2) + "\n")
    print(json.dumps(settings, indent=1))


def run(split: str, model: LanguageModel) -> dict:
    settings = json.loads(FROZEN.read_text())
    confidence = Confidence(np.array(settings["weights"]), settings["cutoff"])
    checker, knowledge, customers = RuleChecker(), Knowledge(), load(split)
    model.seconds = 0
    columns, accepted = test_columns(customers, model, confidence)
    seconds = {"per_file_columns": round(model.seconds / len(customers), 1)}
    result = {"split": split, "columns": columns}
    result["whole files"] = test_files(customers, accepted, checker)
    result["rules"] = test_rules(split, knowledge, model)
    model.seconds = 0
    result["repair"], runs = test_repair(split, checker, knowledge, model)
    seconds["per_file_repair"] = round(model.seconds / len(runs), 1)
    folder = ROOT / "data/ai/runs"
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(runs, ensure_ascii=False, indent=1)
    (folder / f"final_{split}.json").write_text(text, encoding="utf-8")
    return result | {"model_seconds": seconds, "settings": settings}


def main() -> None:
    step, model = sys.argv[1], from_environment()
    if step == "freeze":
        freeze(model)
        return
    split = {"rehearse": "tune", "locked": "locked"}[step]
    if split == "locked":
        if RESULTS["locked"].exists():
            raise SystemExit("The locked test was already opened. It may only be used once.")
        if json.loads(FROZEN.read_text())["code_and_questions_sha256"] != fingerprint():
            raise SystemExit(
                "Code or questions changed after the freeze. Rehearse and freeze again."
            )
    result = run(split, model)
    text = json.dumps(result, indent=2, ensure_ascii=False, default=str)
    RESULTS[split].write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
