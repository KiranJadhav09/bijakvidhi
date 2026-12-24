"""Run every official UBL test case and save what matched."""

import json
import xml.etree.ElementTree as ET
from collections import Counter

from .rules import RuleChecker
from .sources import RAW, ROOT

NS = "{http://difi.no/xsd/vefa/validator/1.0}"
RESULT = ROOT / "results/official_cases.json"


def run(checker: RuleChecker) -> dict:
    cases, mismatches = 0, []
    files = sorted((RAW / "en16931/test").glob("*-unit-UBL/*.xml"))
    for path in files:
        for number, test in enumerate(ET.parse(path).getroot().iter(f"{NS}test"), start=1):
            expected = test.find(f"{NS}assert")
            document = next(child for child in test if not child.tag.startswith(NS))
            failures = checker.check(ET.tostring(document, encoding="unicode"))
            fired = Counter(f.rule for f in failures)
            levels = {f.rule: f.level for f in failures}
            problems = []
            for item in expected:
                kind, rule = item.tag.removeprefix(NS), (item.text or "").strip()
                if kind == "success" and fired[rule]:
                    problems.append(f"{rule} should pass but failed")
                elif kind in ("error", "warning"):
                    wanted = "fatal" if kind == "error" else "warning"
                    count = int(item.get("number", 0))
                    if not fired[rule]:
                        problems.append(f"{rule} should fail but passed")
                    elif levels[rule] != wanted:
                        problems.append(f"{rule} is {levels[rule]}, expected {wanted}")
                    elif count and fired[rule] != count:
                        problems.append(f"{rule} failed {fired[rule]} times, expected {count}")
            cases += 1
            if problems:
                name = f"{path.parent.name}/{path.name}"
                mismatches.append({"file": name, "case": number, "problems": problems})
    return {
        "files": len(files),
        "cases": cases,
        "matched": cases - len(mismatches),
        "mismatches": mismatches,
    }


def main() -> None:
    result = run(RuleChecker())
    RESULT.write_text(json.dumps(result, indent=2) + "\n")
    print(f"{result['matched']} of {result['cases']} official cases matched")
    for item in result["mismatches"]:
        print(" ", item["file"], item["case"], item["problems"])


if __name__ == "__main__":
    main()
