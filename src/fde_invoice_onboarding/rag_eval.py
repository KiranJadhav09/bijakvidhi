"""Does the search find the right passage? This needs no AI and costs nothing."""

import csv
import json
import os

from .knowledge import Knowledge
from .sources import ROOT

RESULT = ROOT / "results/rag_search.json"


def load_questions(split: str) -> list[dict]:
    if split == "locked" and os.environ.get("OPEN_LOCKED_TEST") != "yes":
        raise PermissionError("The locked test is opened once, in Phase 5.")
    with (ROOT / "evals/rag_questions.csv").open(encoding="utf-8") as file:
        rows = [r for r in csv.DictReader(file) if r["split"] == split]
    return [
        {
            "question": r["question"],
            "accepted": set(filter(None, r["accepted_passages"].split("|"))),
        }
        for r in rows
    ]


def score_search(knowledge: Knowledge, split: str) -> dict:
    questions = [q for q in load_questions(split) if q["accepted"]]
    result = {"questions_with_an_answer": len(questions)}
    for method in ("keyword", "meaning", "both"):
        first, six, missed = 0, 0, []
        for item in questions:
            ids = [p.id for p in knowledge.search(item["question"], 6, method)]
            first += bool(item["accepted"] & set(ids[:1]))
            six += bool(item["accepted"] & set(ids))
            if not item["accepted"] & set(ids):
                missed.append(item["question"])
        result[method] = {"right_passage_first": first, "in_top_6": six, "missed": missed}
    return result


def main() -> None:
    result = {"tune": score_search(Knowledge(), "tune")}
    RESULT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
