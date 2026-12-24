import pytest

from fde_invoice_onboarding import final_eval
from fde_invoice_onboarding.final_eval import person_completes, ranges
from fde_invoice_onboarding.generate import load_answer_key
from fde_invoice_onboarding.matcher import add_known_names
from fde_invoice_onboarding.matching import Match
from fde_invoice_onboarding.reader import Table


def column(header, fields, part=None):
    return {"header": header, "fields": fields, "part": part}


def test_person_completes_a_split_number():
    columns = [column("No A", ["invoice_number"], 1), column("No B", ["invoice_number"], 2)]
    accepted = [Match("No A", ["invoice_number"]), Match("No B", [])]
    assert [m.part for m in person_completes(columns, accepted)] == [1, 2]


def test_person_does_not_notice_a_wrong_match():
    columns = [column("Total", ["total_gross"]), column("Net", ["total_net"])]
    accepted = [Match("Total", ["total_net"]), Match("Net", [])]
    assert [m.fields for m in person_completes(columns, accepted)] == [["total_net"], []]


def test_known_name_is_used_only_without_disagreement():
    table = Table(["IBAN", "Currency", "Due Date"], [])
    guesses = [Match("IBAN", []), Match("Currency", ["unit"]), Match("Due Date", ["due_date"])]
    unsure = [Match(h, []) for h in table.headers]
    result = add_known_names(table, guesses, unsure)
    assert [m.fields for m in result] == [["iban"], [], ["due_date"]]


def test_range_contains_the_overall_share():
    group = [{"right": 9, "wrong": 1, "asked": 2}, {"right": 5, "wrong": 0, "asked": 5}]
    from collections import Counter

    low, high = ranges([Counter(g) for g in group])["accepted_share_95"]
    assert low <= 15 / 22 <= high


def test_locked_test_cannot_run_twice_or_after_a_change(tmp_path, monkeypatch):
    done = tmp_path / "locked.json"
    monkeypatch.setitem(final_eval.RESULTS, "locked", done)
    monkeypatch.setattr("sys.argv", ["final_eval", "locked"])
    frozen = tmp_path / "frozen.json"
    frozen.write_text('{"code_and_questions_sha256": "something else"}')
    monkeypatch.setattr(final_eval, "FROZEN", frozen)
    with pytest.raises(SystemExit, match="changed after the freeze"):
        final_eval.main()
    done.write_text("{}")
    with pytest.raises(SystemExit, match="only be used once"):
        final_eval.main()
    monkeypatch.delenv("OPEN_LOCKED_TEST", raising=False)
    with pytest.raises(PermissionError):
        load_answer_key("locked", "C21")
