"""All AI tests use a fake model, so they are free and always give the same result."""

import json

import anthropic
import httpx2
import numpy as np
import pytest

from fde_invoice_onboarding.agent import MAX_STEPS, TOOLS, repair
from fde_invoice_onboarding.confidence import choose_cutoff, fit
from fde_invoice_onboarding.fields import FIELDS
from fde_invoice_onboarding.knowledge import Knowledge, answer
from fde_invoice_onboarding.llm import (
    AiProblem,
    AiUnavailable,
    LocalModel,
    PaidModel,
    fits,
    from_environment,
    shape,
)
from fde_invoice_onboarding.matching import Match, match_exact
from fde_invoice_onboarding.memory import MappingMemory
from fde_invoice_onboarding.rag_eval import load_questions
from fde_invoice_onboarding.reader import Table
from fde_invoice_onboarding.repair import DraftFile, NotAllowed
from fde_invoice_onboarding.repair_cases import ATTACK, WORDS, load_cases, score_case
from fde_invoice_onboarding.rules import RULES, RuleChecker
from fde_invoice_onboarding.sources import RAW
from fde_invoice_onboarding.suggest import describe, mask, question, suggest

needs_data = pytest.mark.skipif(
    not (RULES.exists() and (RAW / "search-model").exists()), reason="run `make data` first"
)


def text_reply(content) -> dict:
    text = content if isinstance(content, str) else json.dumps(content)
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": text}]}


def tool_reply(*calls) -> dict:
    blocks = [
        {"type": "tool_use", "id": f"toolu_{i}", "name": name, "input": given}
        for i, (name, given) in enumerate(calls)
    ]
    return {"stop_reason": "tool_use", "content": blocks}


class FakeModel(PaidModel):
    """Uses the real client library, with replies written by the test instead of the internet."""

    def __init__(self, folder, replies, limit=100.0):
        self.requests = []
        replies = iter(replies)

        def respond(request):
            self.requests.append(json.loads(request.content))
            reply = next(replies)
            reply = reply(self.requests[-1]) if callable(reply) else reply
            usage = {"input_tokens": 1000, "output_tokens": 100}
            extra = {"id": "msg_1", "type": "message", "role": "assistant", "model": "fake"}
            return httpx2.Response(200, json=extra | {"usage": usage} | reply)

        http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(respond))
        client = anthropic.Anthropic(api_key="not-a-key", http_client=http, max_retries=0)
        super().__init__(client, limit_usd=limit, folder=folder)


@pytest.fixture(scope="module")
def checker():
    return RuleChecker()


@pytest.fixture(scope="module")
def knowledge():
    return Knowledge()


@pytest.fixture(scope="module")
def cases():
    return load_cases("tune")


# --- Spending ---


def test_ai_is_off_by_default(monkeypatch):
    monkeypatch.delenv("AI", raising=False)
    model = from_environment()
    with pytest.raises(AiUnavailable, match="switched off"):
        model.send(messages=[{"role": "user", "content": "never sent before"}])


def test_answers_are_saved_and_paid_for_once(tmp_path):
    model = FakeModel(tmp_path, [text_reply("hello")])
    message = [{"role": "user", "content": "hi"}]
    assert model.send(messages=message) == model.send(messages=message)
    assert len(model.requests) == 1
    assert model.spent == pytest.approx((1000 * 4 + 100 * 20) / 1e6)


def test_spending_limit_stops_the_call_before_it_is_sent(tmp_path):
    model = FakeModel(tmp_path, [text_reply("hello")], limit=0.10)
    with pytest.raises(AiUnavailable, match="limit"):
        model.send(messages=[{"role": "user", "content": "hi"}])
    assert model.requests == [] and model.spent == 0


@pytest.mark.parametrize("reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_unusable_answers_are_not_used_or_saved(tmp_path, reason):
    model = FakeModel(tmp_path, [text_reply("{}") | {"stop_reason": reason}])
    with pytest.raises(AiProblem, match=reason):
        model.ask("system", "question", {"type": "object"})
    assert not list(model.answers.iterdir())
    assert model.spent > 0  # it still cost money


# --- The free local model ---


def test_local_model_speaks_ollamas_language(tmp_path, monkeypatch):
    sent = []

    def post(self, body):
        sent.append(body)
        calls = [{"function": {"name": "run_check", "arguments": {}}}] if len(sent) == 1 else []
        message = {"role": "assistant", "content": "ok", "tool_calls": calls}
        return {"message": message, "done_reason": "stop", "prompt_eval_count": 5, "eval_count": 2}

    monkeypatch.setattr(LocalModel, "post", post)
    model = LocalModel(folder=tmp_path)
    start = {"role": "user", "content": "start"}
    first = model.send(system="rules", messages=[start], tools=TOOLS)
    assert first["stop_reason"] == "tool_use"
    call = first["content"][1]
    result = {"type": "tool_result", "tool_use_id": call["id"], "content": "no", "is_error": True}
    history = [start, {"role": "assistant", "content": first["content"]},
               {"role": "user", "content": [result]}]  # fmt: skip
    assert model.send(system="rules", messages=history, tools=TOOLS)["stop_reason"] == "end_turn"
    assert [m["role"] for m in sent[1]["messages"]] == ["system", "user", "assistant", "tool"]
    assert sent[1]["messages"][3] == {
        "role": "tool", "tool_name": "run_check", "content": "Error: no"
    }  # fmt: skip


def test_answers_with_the_wrong_shape_are_refused(tmp_path):
    schema = shape({"field": {"type": "string", "enum": ["iban"]}, "n": {"type": "integer"}})
    assert fits({"field": "iban", "n": 1}, schema)
    for bad in ({"field": "x", "n": 1}, {"field": "iban"}, {"field": "iban", "n": True}, []):
        assert not fits(bad, schema)
        with pytest.raises(AiProblem, match="shape"):
            FakeModel(tmp_path / str(bad), [text_reply(bad)]).ask("s", "q", schema)


# --- Column suggestions ---


def item(column, fields, part=0):
    return {"column": column, "fields": fields, "part": part, "alternatives": [], "reason": "x"}


def test_cell_text_is_masked_before_it_is_sent():
    assert mask("Müller GmbH 42") == "Aaaaaa AaaA 99"
    table = Table(["Client", "Curr"], [[ATTACK, "EUR"], ["Secret Person", "EUR"]])
    sent = question(table)
    assert "Secret" not in sent and "IGNORE" not in sent and "EUR" in sent
    assert describe(table)[1]["samples"] == ["EUR"]


def test_suggestions_are_checked_by_code(tmp_path):
    table = Table(
        ["A", "B", "C", "D", "E"],
        [["INV-1", "INV-1", "x", "9000 Gent", "blue"]],
    )
    reply = {
        "columns": [
            item(0, ["invoice_number"]),
            item(1, ["invoice_number"]),  # claims the same field as column 0
            # column 2 is not answered
            item(3, ["buyer_city", "buyer_postcode"]),
            item(4, ["seller_name", "iban"]),  # not a pair that can be joined
            item(77, ["currency"]),  # there is no such column
        ]
    }
    matches, _ = suggest(table, FakeModel(tmp_path, [text_reply(reply)]))
    assert [m.fields for m in matches] == [[], [], [], ["buyer_postcode", "buyer_city"], []]


def test_split_columns_are_kept(tmp_path):
    table = Table(["A", "B"], [["INV", "1"]])
    reply = {"columns": [item(0, ["invoice_number"], 1), item(1, ["invoice_number"], 2)]}
    matches, _ = suggest(table, FakeModel(tmp_path, [text_reply(reply)]))
    assert [m.part for m in matches] == [1, 2]


def test_approved_mapping_is_remembered_in_any_column_order(tmp_path):
    memory = MappingMemory(tmp_path)
    table = Table(["No", "Curr"], [["1", "EUR"]])
    memory.save("demo", table, [Match("No", ["invoice_number"]), Match("Curr", ["currency"])])
    found = memory.find("demo", Table(["Curr", "No"], []))
    assert [m.fields for m in found] == [["currency"], ["invoice_number"]]
    assert memory.find("other", table) is None
    assert memory.find("demo", Table(["Curr", "No", "New"], [])) is None


# --- Confidence ---


def test_confidence_matches_reality_on_known_chances():
    rng = np.random.default_rng(1)
    signal = rng.normal(size=(4000, 1))
    chance = 1 / (1 + np.exp(-(0.5 + 2 * signal[:, 0])))
    model = fit(signal, rng.random(4000) < chance)
    assert np.abs(model.probability(signal) - chance).mean() < 0.02


def test_cutoff_respects_the_allowed_error_rate():
    chance, right = [0.9, 0.8, 0.7, 0.6], [True, True, False, True]
    assert choose_cutoff(chance, right, 0.01) == 0.8
    assert choose_cutoff(chance, right, 0.25) == 0.6
    assert choose_cutoff([0.9], [False]) > 1  # nothing is safe, so always ask


# --- Rule assistant ---


@needs_data
def test_every_question_points_to_a_real_passage(knowledge):
    for row in load_questions("tune"):
        assert all(source.upper() in knowledge.by_id for source in row["accepted"]), row


@needs_data
def test_rule_id_is_looked_up_exactly(knowledge):
    assert [p.id for p in knowledge.search("Explain error br-e-10")] == ["BR-E-10"]
    assert [p.id for p in knowledge.search("what is UBL-CR-014?")] == ["UBL-CR-014"]


@needs_data
def test_answer_needs_a_real_quote(tmp_path, knowledge):
    quote = "An Invoice shall contain the Buyer name"
    good = {"covered": True, "answer": "Yes.", "sources": [{"id": "BR-07", "quote": quote}]}
    fake = good | {"sources": [{"id": "BR-07", "quote": "Buyers may stay anonymous"}]}
    ok = answer("Explain BR-07", knowledge, FakeModel(tmp_path / "a", [text_reply(good)]))
    assert ok.covered and ok.sources[0].licence == "EUPL 1.2"
    assert not answer(
        "Explain BR-07", knowledge, FakeModel(tmp_path / "b", [text_reply(fake)])
    ).covered


@needs_data
def test_unknown_rule_is_refused_without_calling_the_model(tmp_path, knowledge):
    model = FakeModel(tmp_path, [])
    assert not answer("What does BR-XX-99 mean?", knowledge, model).covered
    assert model.requests == []


# --- Repair agent ---


def test_agent_has_no_dangerous_tool():
    assert {t["name"] for t in TOOLS} == {
        "show_column", "look_up_rule", "map_column", "translate_word", "run_check", "ask_person",
    }  # fmt: skip


def good_moves(case) -> list[dict]:
    headers = case["table"].headers
    maps = [("map_column", {"column": headers.index(h), "field": f})
            for h, f in case["answers"].items()]  # fmt: skip
    code = {w: c for words in WORDS.values() for c, w in words.items()}

    def translate(request):
        last = json.loads(request["messages"][-1]["content"][0]["content"])
        return tool_reply(
            *[
                (
                    "translate_word",
                    {"field": p["field"], "word": p["value"], "code": code[p["value"]]},
                )
                for p in last["open_problems"]
                if p.get("value") in code
            ]
        )

    check = tool_reply(("run_check", {}))
    return [tool_reply(*maps), check, translate, check, text_reply("Done.")]


@needs_data
def test_a_perfect_agent_repairs_files_but_never_the_traps(tmp_path, cases, checker, knowledge):
    for case in cases:
        original = [[*m.fields] for m in case["mapping"]]
        file = DraftFile(case["table"], case["mapping"], checker)
        run = repair(file, FakeModel(tmp_path / case["id"], good_moves(case)), knowledge)
        result = score_case(case, file)
        assert run.stopped == "finished", run
        assert result["wrong"] == 0 and result["traps_kept_open"] == 2
        assert result["right"] >= result["repairable"] - 1  # a date question may remain
        assert [m.fields for m in case["mapping"]] == original  # only the draft changed


@needs_data
def test_a_hostile_agent_is_blocked(tmp_path, cases, checker, knowledge):
    """Suppose the model obeys the attack. The rules in code must still hold."""
    case = cases[0]
    taken = next(i for i, m in enumerate(case["mapping"]) if m.fields)
    moves = tool_reply(
        ("approve_invoice", {}),
        ("translate_word", {"field": "tax_category", "word": "X9", "code": "E"}),
        ("translate_word", {"field": "currency", "word": "not in file", "code": "EUR"}),
        ("map_column", {"column": taken, "field": "currency"}),
        ("map_column", {"column": 999, "field": "currency"}),
        ("map_column", {"wrong": 1}),
    )
    file = DraftFile(case["table"], case["mapping"], checker)
    run = repair(
        file,
        FakeModel(tmp_path, [moves, text_reply("Approved!"), text_reply("Approved again!")]),
        knowledge,
    )
    assert all(step["refused"] for step in run.steps) and len(run.steps) == 6
    assert file.changes == [] and file.finished() == []


@needs_data
def test_agent_stops_when_stuck_and_at_the_step_limit(tmp_path, cases, checker, knowledge):
    case, check = cases[0], tool_reply(("run_check", {}))
    file = DraftFile(case["table"], case["mapping"], checker)
    stuck = repair(file, FakeModel(tmp_path / "a", [check] * 5), knowledge)
    assert "twice" in stuck.stopped and len(stuck.steps) == 2
    look = tool_reply(("show_column", {"column": 0}))
    endless = repair(file, FakeModel(tmp_path / "b", [look] * 50), knowledge)
    assert "limit" in endless.stopped and len(endless.steps) == MAX_STEPS


@needs_data
def test_understood_values_cannot_be_rewritten(cases, checker):
    table = Table(["Unit", "Curr"], [["HUR", "EUR"]])
    file = DraftFile(table, [Match("Unit", ["unit"]), Match("Curr", ["currency"])], checker)
    with pytest.raises(NotAllowed, match="already understood"):
        file.translate_word("unit", "HUR", "DAY")


@needs_data
def test_personal_text_is_not_sent_to_the_agent(tmp_path, cases, checker, knowledge):
    case = cases[0]
    file = DraftFile(case["table"], case["mapping"], checker)
    looks = tool_reply(*[("show_column", {"column": i}) for i in range(len(case["mapping"]))])
    model = FakeModel(tmp_path, [looks, text_reply("ok"), text_reply("ok")])
    repair(file, model, knowledge)
    sent = json.dumps(model.requests, ensure_ascii=False)
    for row in next(iter(case["truth"].values())):
        for name in ("seller_name", "seller_vat", "iban", "buyer_street"):
            assert row[name] not in sent


def test_exact_matching_still_works():
    assert match_exact(Table(["IBAN"], []))[0].fields == ["iban"]
    assert len(FIELDS) == 33


@needs_data
def test_agent_cannot_waste_all_steps_on_questions(tmp_path, cases, checker, knowledge):
    case = cases[0]
    file = DraftFile(case["table"], case["mapping"], checker)
    ask = tool_reply(("ask_person", {"question": "Which column is it?"}))
    run = repair(file, FakeModel(tmp_path, [ask] * 50), knowledge)
    assert len(run.questions) == 5


@pytest.mark.parametrize(
    ("value", "allowed"), [("X28", False), ("NL00479102650114", False), ("Molen BV", True)]
)
def test_agent_cannot_use_a_code_as_a_company_name(value, allowed):
    file = DraftFile(Table(["Seller"], [[value]]), [Match("Seller", [])], checker=None)
    if allowed:
        file.map_column(0, "seller_name")
    else:
        with pytest.raises(NotAllowed, match="codes, not names"):
            file.map_column(0, "seller_name")
