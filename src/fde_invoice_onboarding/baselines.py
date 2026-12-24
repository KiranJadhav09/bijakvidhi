"""Score the simple methods. Uses build and tune customers only."""

import csv
import json
from collections import Counter, defaultdict

from .convert import convert
from .generate import OUT, flatten, load_answer_key, make_customer, read_items
from .matching import KNOWN, Match, match_exact, match_fuzzy, plain
from .reader import Table, read_table
from .rules import RuleChecker
from .sources import ROOT
from .ubl import to_ubl

RESULT = ROOT / "results/baselines.json"
METHODS = {"exact names": match_exact, "fuzzy names and values": match_fuzzy}


def score(matches: list[Match], truth: list[list[str]]) -> Counter:
    result = Counter()
    for match, fields in zip(matches, truth, strict=True):
        if not match.fields:
            result["asked, belongs to a field" if fields else "asked, not an invoice field"] += 1
        else:
            result["right" if set(match.fields) == set(fields) else "wrong"] += 1
    return result


def with_rates(count: Counter) -> dict:
    accepted = count["right"] + count["wrong"]
    return dict(sorted(count.items())) | {
        "columns": count.total(),
        "accepted_share": round(accepted / count.total(), 3),
        "wrong_share_of_accepted": round(count["wrong"] / accepted, 3) if accepted else None,
    }


def without_names(headers: list[str]) -> dict[str, set[str]]:
    """Remove this customer's own column names from the list the matcher knows.

    Build and tune customers were made from that list, so without this step the
    score would mostly show that the list can recognise itself.
    """
    used = {plain(h) for h in headers}

    def was_used(name):
        return (
            name in used
            or {name + "pc", name + "a", name + "b"} & used  # joined and split columns
            or any(len(h) >= 8 and name.startswith(h) for h in used)  # shortened names
        )

    return {field: {n for n in pool if not was_used(n)} for field, pool in KNOWN.items()}


def score_mapping(split: str, hide_names: bool) -> dict:
    totals, mistakes = defaultdict(Counter), defaultdict(Counter)
    for folder in sorted((OUT / split).iterdir()):
        table = read_table((folder / "export.csv").read_bytes(), "export.csv")
        truth = [c["fields"] for c in load_answer_key(split, folder.name)["columns"]]
        known = without_names(table.headers) if hide_names else KNOWN
        for name, method in METHODS.items():
            matches = method(table, known)
            totals[name] += score(matches, truth)
            for match, fields in zip(matches, truth, strict=True):
                if match.fields and set(match.fields) != set(fields):
                    right = "+".join(fields) or "nothing"
                    chosen = "+".join(match.fields)
                    mistakes[name][f"{match.header}: chose {chosen}, should be {right}"] += 1
    return {n: with_rates(c) | {"mistakes": dict(mistakes[n])} for n, c in totals.items()}


def score_erp() -> dict:
    """Real ERP column names, without values, so this is harder than a real file."""
    result = {}
    with (ROOT / "evals/erp_headers.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    for name, method in METHODS.items():
        count = Counter()
        for source in ("erpnext", "odoo"):
            part = [r for r in rows if r["source"] == source]
            for match, row in zip(
                method(Table([r["header"] for r in part], [])), part, strict=True
            ):
                accepted = set(row["accepted_fields"].split("|")) - {"none"}
                if not match.fields:
                    kind = "belongs to a field" if accepted else "not an invoice field"
                    count[f"asked, {kind}"] += 1
                else:
                    count["right" if set(match.fields) <= accepted else "wrong"] += 1
        result[name] = with_rates(count)
    return result


def right_mapping(customer: dict) -> list[Match]:
    return [Match(c["header"], c["fields"], 1.0, c["part"]) for c in customer["columns"]]


def same_facts(invoice, truth: list[dict], absent: list[str]) -> bool:
    def clean(rows):
        return [{k: str(v) for k, v in r.items() if k not in absent} for r in rows]

    return clean(flatten(invoice)) == clean(truth)


def score_conversion(split: str, numbers: range, checker: RuleChecker) -> dict:
    """Use the right column mapping, so only reading and repair are tested."""
    pool = read_items()[split]
    result = {}
    for version in ("clean", "damaged"):
        count, missed = Counter(), Counter()
        for number in numbers:
            customer = make_customer(number, split, pool)
            headers = [c["header"] for c in customer["columns"]]
            rows = customer["clean_rows" if version == "clean" else "rows"]
            truth, faults = defaultdict(list), defaultdict(list)
            for row in customer["truth"]:
                truth[row["invoice_number"]].append(row)
            for fault in customer["faults"] if version == "damaged" else []:
                faults[fault["invoice"]].append(fault)
            for draft in convert(Table(headers, rows), right_mapping(customer)):
                known = faults[draft.number]
                must_ask = any(f["repair"] == "ask" for f in known)
                if not draft.ready:
                    count["stopped, as it should" if must_ask else "stopped without need"] += 1
                    continue
                absent = customer["about"]["dropped"]
                right = same_facts(draft.invoice, truth[draft.number], absent)
                xml = to_ubl(draft.invoice)
                valid = not checker.errors(xml) and not checker.structure(xml)
                count["finished, valid and right" if right and valid else "finished but wrong"] += 1
                if valid and not right:
                    missed.update({f["kind"] for f in known})
        result[version] = dict(sorted(count.items())) | {"faults_missed": dict(missed)}
    return result


def main() -> None:
    checker = RuleChecker()
    result = {
        "mapping_known_names": {s: score_mapping(s, False) for s in ("build", "tune")},
        "mapping_hidden_names": {s: score_mapping(s, True) for s in ("build", "tune")},
        "mapping_erp_names_only": score_erp(),
        "conversion": {
            "build": score_conversion("build", range(1, 16), checker),
            "tune": score_conversion("tune", range(16, 21), checker),
        },
    }
    RESULT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
