"""These tests use a real PostgreSQL database, in a separate schema that is removed afterwards."""

import json
import logging
import os
import threading
import uuid
from datetime import timedelta

import psycopg
import pytest

from fde_invoice_onboarding.checker import CheckerProcess
from fde_invoice_onboarding.delivery import MockNetwork
from fde_invoice_onboarding.generate import OUT, load_answer_key
from fde_invoice_onboarding.knowledge import Knowledge
from fde_invoice_onboarding.llm import LanguageModel
from fde_invoice_onboarding.reader import FileProblem
from fde_invoice_onboarding.store import Store
from fde_invoice_onboarding.workflow import (
    MAX_ATTEMPTS,
    Problem,
    Workflow,
    check_answer,
    put_saved_first,
)

URL = os.environ.get("DATABASE_URL") or next(
    (
        line.partition("=")[2].strip()
        for line in ((OUT.parents[1] / ".env").read_text().splitlines())
        if line.startswith("DATABASE_URL=")
    )
    if (OUT.parents[1] / ".env").exists()
    else iter(()),
    "",
)


def database_works() -> bool:
    try:
        psycopg.connect(URL, connect_timeout=2).close()
        return bool(URL)
    except psycopg.OperationalError:
        return False


READY = database_works() and (OUT / "build").exists()
assert READY or not os.environ.get("CI"), "The database tests must not be skipped in CI"
pytestmark = pytest.mark.skipif(not READY, reason="run `make db` and `make data` first")


@pytest.fixture(scope="module")
def parts():
    checker = CheckerProcess()
    yield checker, Knowledge()
    checker.close()


@pytest.fixture
def flow(tmp_path, parts):
    """A workflow without AI. This also proves that everything works when AI is down."""
    schema = f"test_{uuid.uuid4().hex}"
    with psycopg.connect(URL) as db:
        db.execute(f"CREATE SCHEMA {schema}")
    store = Store(URL, schema)
    store.create_tables()
    workflow = Workflow(store, LanguageModel(folder=tmp_path), *parts)
    workflow.network.mood = lambda key, attempt: "fine"
    workflow.first_wait = 0
    yield workflow
    with psycopg.connect(URL) as db:
        db.execute(f"DROP SCHEMA {schema} CASCADE")


KEY = load_answer_key("build", "C01") if READY else {}
CONTENT = (OUT / "build/C01/export.csv").read_bytes() if READY else b""


def right_columns(key=KEY):
    return [{"header": c["header"], "fields": c["fields"], "part": c["part"]}
            for c in key["columns"]]  # fmt: skip


def mapped(flow, customer="acme", content=CONTENT):
    file_id = flow.upload(customer, "export.csv", content, "Asha")["id"]
    file = flow.suggest(customer, file_id)
    if file["state"] == "uploaded":
        columns = right_columns()
        file = flow.confirm(customer, file_id, file["revision"], columns, [], "Asha")
    return file


def answer_all(flow, file):
    """Answer every open question from the answer key, until none is left."""
    truth = {}
    for row in KEY["truth"]:
        truth[row["invoice_number"], row["line_id"]] = row
        truth.setdefault((row["invoice_number"], ""), row)
    for _ in range(4):
        given = [
            {"invoice": i["number"], "field": q["field"], "line": q["line"],
             "value": str(truth[i["number"], q["line"]][q["field"]])}
            for i in file["invoices"] for q in i["issues"] if not q["safe"]
        ]  # fmt: skip
        if not given:
            return file
        file = flow.answer(file["customer"], file["id"], file["revision"], given, "Asha")
    raise AssertionError(given)


def approve_all(flow, file):
    numbers = [i["number"] for i in file["invoices"]]
    return flow.approve(file["customer"], file["id"], file["revision"], numbers, "Asha")


def states(file):
    return {i["state"] for i in file["invoices"]}


def test_whole_path_without_ai(flow):
    file = mapped(flow)
    assert file["ai"].startswith("unavailable")
    assert states(file) == {"needs review"}
    file = approve_all(flow, answer_all(flow, file))
    assert states(file) == {"validated"}
    assert flow.deliver_due()["delivered"] == len(file["invoices"])
    assert states(flow.show("acme", file["id"])) == {"delivered"}
    numbers = flow.monitoring("acme")
    assert numbers["delivered"] == len(file["invoices"])
    assert 0 < numbers["ready_at_first"] < 1
    assert numbers["files_without_ai"] == 1


def test_same_file_twice_is_one_file(flow):
    first = flow.upload("acme", "a.csv", CONTENT, "Asha")
    second = flow.upload("acme", "b.csv", CONTENT, "Ben")
    assert second == {"id": first["id"], "already_uploaded": True}
    assert flow.upload("other", "a.csv", CONTENT, "Ben")["already_uploaded"] is False


def test_same_invoice_in_two_files_is_approved_once(flow):
    first = answer_all(flow, mapped(flow))
    second = answer_all(flow, mapped(flow, content=CONTENT + b"\r\n"))
    assert first["id"] != second["id"]
    approve_all(flow, first)
    with pytest.raises(Problem, match="already approved"):
        approve_all(flow, second)
    assert states(flow.show("acme", second["id"])) == {"needs review"}


def test_open_question_blocks_approval(flow):
    file = mapped(flow)
    waiting = [i["number"] for i in file["invoices"] if any(not q["safe"] for q in i["issues"])]
    assert waiting
    with pytest.raises(Problem, match="not ready"):
        flow.approve("acme", file["id"], file["revision"], waiting[:1], "Asha")


def test_outdated_screen_cannot_change_anything(flow):
    file = answer_all(flow, mapped(flow))
    with pytest.raises(Problem) as error:
        flow.approve("acme", file["id"], file["revision"] - 1, [file["invoices"][0]["number"]], "B")
    assert error.value.status == 409


def test_another_customer_cannot_see_a_file(flow):
    file = mapped(flow)
    with pytest.raises(Problem, match="does not exist"):
        flow.show("other", file["id"])
    assert flow.events("other", file["id"]) == []


def test_audit_trail_names_every_change_and_is_final(flow):
    file = approve_all(flow, answer_all(flow, mapped(flow)))
    events = flow.events("acme", file["id"])
    answered = [e for e in events if e["action"] == "question answered"]
    assert answered and all(e["actor"] == "Asha" and e["new"] for e in answered)
    repaired = [e for e in events if e["action"] == "repaired format"]
    assert repaired and all(e["actor"] == "program" and e["old"] != e["new"] for e in repaired)
    assert {e["invoice"] for e in events if e["action"] == "approved"} == {
        i["number"] for i in file["invoices"]
    }
    with flow.store.connect() as db, pytest.raises(psycopg.Error, match="cannot be changed"):
        db.execute("DELETE FROM events")


def test_saved_mapping_is_used_again(flow):
    first = mapped(flow)
    second = mapped(flow, content=CONTENT + b"\r\n")
    assert second["state"] == "mapped" and second["ai"] == "not used"
    assert second["mapping_version"] == first["mapping_version"] == 1


def test_changed_columns_give_a_warning(flow):
    mapped(flow)
    header, rest = CONTENT.split(b"\n", 1)
    name = KEY["columns"][0]["header"].encode()
    changed = header.replace(name, b"Brand New", 1) + b"\n" + rest
    file_id = flow.upload("acme", "new.csv", changed, "Asha")["id"]
    file = flow.suggest("acme", file_id)
    assert file["state"] == "uploaded"
    assert "New columns: Brand New" in file["warning"]
    sources = [c["source"] for c in file["suggestion"]["columns"]]
    assert sources.count("saved mapping") == len(sources) - 1


def test_undo_restores_an_older_mapping(flow):
    file = mapped(flow)
    columns = right_columns()
    last = next(c for c in columns if c["fields"] and c["fields"] != ["invoice_number"])
    last["fields"] = []
    flow.confirm("acme", file["id"], file["revision"], columns, [], "Ben")
    assert flow.restore("acme", 1, "Asha") == 3
    newest, _, oldest = flow.mappings("acme")
    assert newest["columns"] == oldest["columns"]
    assert newest["note"] == "restored version 1"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda c: c[0].update(fields=["made_up"]), "unknown field"),
        (lambda c: c.pop(), "every column"),
        (lambda c: [x.update(fields=["total_net"], part=None) for x in c[:2]], "number|Two"),
    ],
)
def test_wrong_mapping_is_refused(flow, change, message):
    file_id = flow.upload("acme", "a.csv", CONTENT, "Asha")["id"]
    file = flow.suggest("acme", file_id)
    columns = right_columns()
    change(columns)
    with pytest.raises(Problem, match=message):
        flow.confirm("acme", file_id, file["revision"], columns, [], "Asha")


def test_a_vat_code_cannot_be_translated(flow):
    file_id = flow.upload("acme", "a.csv", CONTENT, "Asha")["id"]
    file = flow.suggest("acme", file_id)
    word = {"field": "tax_category", "word": "X9", "code": "S"}
    with pytest.raises(Problem, match="cannot be translated"):
        flow.confirm("acme", file_id, file["revision"], right_columns(), [word], "Asha")


# --- Delivery ---


def ready_to_send(flow):
    return approve_all(flow, answer_all(flow, mapped(flow)))


def in_network(flow):
    with flow.store.connect() as db:
        return db.execute("SELECT count(*) AS n FROM mock_network").fetchone()["n"]


def test_lost_answer_does_not_create_a_second_invoice(flow):
    file = ready_to_send(flow)
    flow.network.mood = lambda key, attempt: "lost answer" if attempt == 1 else "fine"
    assert flow.deliver_due(limit=len(file["invoices"]))["waiting"] == len(file["invoices"])
    assert flow.deliver_due()["delivered"] == len(file["invoices"])
    assert in_network(flow) == len(file["invoices"])
    assert {i["attempts"] for i in flow.show("acme", file["id"])["invoices"]} == {2}


def test_delivery_stops_after_the_last_attempt_and_can_be_restarted(flow):
    file = ready_to_send(flow)
    flow.network.mood = lambda key, attempt: "busy"
    flow.deliver_due(limit=1000)
    failed = flow.show("acme", file["id"])["invoices"]
    assert {(i["state"], i["attempts"]) for i in failed} == {("failed", MAX_ATTEMPTS)}
    flow.network.mood = lambda key, attempt: "fine"
    flow.retry("acme", failed[0]["id"], "Asha")
    assert flow.deliver_due()["delivered"] == 1


def test_rejected_invoice_is_not_repeated_but_can_be_sent_again_in_a_new_file(flow):
    file = ready_to_send(flow)
    flow.network.mood = lambda key, attempt: "reject"
    flow.deliver_due()
    rejected = flow.show("acme", file["id"])["invoices"]
    assert {(i["state"], i["attempts"]) for i in rejected} == {("failed", 1)}
    with pytest.raises(Problem, match="ran out of attempts"):
        flow.retry("acme", rejected[0]["id"], "Asha")
    again = answer_all(flow, mapped(flow, content=CONTENT + b"\r\n"))
    assert states(approve_all(flow, again)) == {"validated"}


def test_two_workers_send_each_invoice_once(flow):
    file = ready_to_send(flow)
    sent, send = [], flow.network.send
    flow.network.send = lambda key, xml, attempt: sent.append(key) or send(key, xml, attempt)
    workers = [threading.Thread(target=flow.deliver_due) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert len(sent) == len(set(sent)) == len(file["invoices"])


def test_waiting_time_doubles(flow):
    ready_to_send(flow)
    flow.first_wait = 30
    flow.network.mood = lambda key, attempt: "busy"
    flow.deliver_due(limit=1)
    with flow.store.connect() as db:
        wait = db.execute(
            "SELECT max(next_try) - now() AS wait FROM invoices WHERE attempts = 1"
        ).fetchone()["wait"]
    assert timedelta(seconds=25) < wait <= timedelta(seconds=30)
    assert flow.deliver_due(limit=1)["waiting"] == 1  # the next one, not the same one


def test_mock_network_shows_every_kind_of_trouble(flow):
    network = MockNetwork(flow.store)
    assert {network.mood(str(i), 1) for i in range(200)} == {
        "reject", "busy", "lost answer", "fine",
    }  # fmt: skip


# --- Logs and small helpers ---


def test_logs_hold_no_invoice_contents(flow, caplog):
    caplog.set_level(logging.INFO)
    flow.deliver_due()
    file = ready_to_send(flow)
    flow.deliver_due()
    text = caplog.text
    assert json.loads(caplog.messages[-1])["delivered"] == len(file["invoices"])
    secrets = {row[name] for row in KEY["truth"] for name in ("seller_name", "buyer_name", "iban")}
    secrets |= {row["invoice_number"] for row in KEY["truth"]} | {"export.csv", "acme", "Asha"}
    assert not [secret for secret in secrets if secret in text]


def test_answers_are_checked_and_put_in_one_form():
    assert check_answer("issue_date", "2026-03-04") == "2026-03-04"
    assert check_answer("unit_price", "1.500") == "1.5000"
    for field, value in (("issue_date", "03/04/2026"), ("tax_category", "X9"), ("iban", " ")):
        with pytest.raises(Problem):
            check_answer(field, value)


def test_new_guess_cannot_take_a_confirmed_field():
    new = [{"header": "A", "fields": ["iban"], "part": None, "sure": True, "source": "AI"},
           {"header": "B", "fields": [], "part": None, "sure": False, "source": "AI"}]  # fmt: skip
    result = put_saved_first(new, {"B": {"header": "B", "fields": ["iban"], "part": None}})
    assert [(c["fields"], c["sure"]) for c in result] == [([], False), (["iban"], True)]


def test_damaged_file_is_not_stored(flow):
    with pytest.raises(FileProblem):
        flow.upload("acme", "a.pdf", b"%PDF", "Asha")
    assert flow.files("acme") == []


def test_a_crashed_rule_engine_is_started_again(parts):
    checker = parts[0]
    checker.errors("<Invoice/>")
    for process in list(checker.pool._processes.values()):
        process.kill()
        process.join()
    assert isinstance(checker.errors("<Invoice/>"), list)


def test_programs_can_start_at_the_same_moment(flow):
    problems = []

    def start():
        try:
            flow.store.create_tables()
        except psycopg.Error as error:
            problems.append(error)

    programs = [threading.Thread(target=start) for _ in range(6)]
    for program in programs:
        program.start()
    for program in programs:
        program.join()
    assert problems == []


# --- The repair agent inside the workflow ---


class OneRepair(LanguageModel):
    """A stand-in for the AI: it maps one column, tries something forbidden, then stops."""

    def __init__(self, folder, column):
        super().__init__("fake", folder)
        self.replies = [
            [("map_column", {"column": column, "field": "item_name"}), ("approve", {})],
            [], [],
        ]  # fmt: skip

    def call(self, request):
        calls = [{"type": "tool_use", "id": str(i), "name": name, "input": given}
                 for i, (name, given) in enumerate(self.replies.pop(0))]  # fmt: skip
        return {"stop_reason": "tool_use" if calls else "end_turn",
                "content": calls or [{"type": "text", "text": "Done."}]}  # fmt: skip


def with_strange_item_column(flow):
    index = next(i for i, c in enumerate(KEY["columns"]) if c["fields"] == ["item_name"])
    header, rest = CONTENT.split(b"\n", 1)
    changed = header.replace(KEY["columns"][index]["header"].encode(), b"Qqqq", 1) + b"\n" + rest
    file_id = flow.upload("acme", "a.csv", changed, "Asha")["id"]
    file = flow.suggest("acme", file_id)
    assert not file["suggestion"]["columns"][index]["sure"]
    return file, index


def test_agent_only_proposes_and_a_person_confirms(flow, tmp_path):
    file, index = with_strange_item_column(flow)
    flow.model = OneRepair(tmp_path, index)
    after = flow.repair("acme", file["id"])
    column = after["suggestion"]["columns"][index]
    assert (column["fields"], column["source"], column["sure"]) == (
        ["item_name"], "repair agent", False,
    )  # fmt: skip
    assert after["state"] == "uploaded" and after["invoices"] == []
    assert flow.mappings("acme") == []
    assert [e["action"] for e in flow.events("acme", file["id"]) if e["actor"] == "AI"] == [
        "proposed: map column"
    ]


def test_repair_without_ai_changes_nothing(flow):
    file, _ = with_strange_item_column(flow)
    with pytest.raises(Problem, match="fill in the columns yourself") as error:
        flow.repair("acme", file["id"])
    assert error.value.status == 503
    assert flow.show("acme", file["id"])["revision"] == file["revision"]
