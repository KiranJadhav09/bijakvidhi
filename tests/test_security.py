"""One test for each attack in docs/security.md."""

import io
import json
import logging
import re
import threading
import time
import types
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import httpx
import psycopg
import pytest
from conftest import READY
from fastapi.testclient import TestClient
from openpyxl import Workbook

from fde_invoice_onboarding import access
from fde_invoice_onboarding.access import new_key, remove_keys
from fde_invoice_onboarding.app import api, app, get_workflow
from fde_invoice_onboarding.generate import OUT, load_answer_key
from fde_invoice_onboarding.llm import AiUnavailable, LanguageModel, PaidModel
from fde_invoice_onboarding.reader import FileProblem, read_table
from fde_invoice_onboarding.rules import RuleChecker
from fde_invoice_onboarding.sources import ROOT
from fde_invoice_onboarding.workflow import Problem

CSV = b"No,Item\n1,Chair\n"

# --- Harmful files ---


def excel(change=lambda text: text, rows=(("No", "Item"), ("1", "Chair"), ("2", "Desk"))) -> bytes:
    """An Excel file whose first sheet was rewritten by an attacker."""
    book, file, result = Workbook(), io.BytesIO(), io.BytesIO()
    for row in rows:
        book.active.append(row)
    book.save(file)
    with zipfile.ZipFile(file) as old, zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            text = old.read(name).decode()
            new.writestr(name, change(text) if name.endswith("sheet1.xml") else text)
    return result.getvalue()


def with_entity(definition: str, uses: int = 1):
    def change(text: str) -> str:
        text = text[text.index("<worksheet") :]
        row = f'<row r="4"><c r="A4" t="str"><v>{"&a;" * uses}</v></c></row></sheetData>'
        return f"<!DOCTYPE w [<!ENTITY a {definition}>]>{text.replace('</sheetData>', row)}"

    return change


@pytest.fixture
def outside():
    """A small web server on this computer. It notes whether anything tried to reach it."""
    visits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            visits.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/secret", visits
    server.shutdown()


def test_the_attack_builder_makes_a_readable_file():
    assert read_table(excel(), "a.xlsx").rows == [["1", "Chair"], ["2", "Desk"]]


def test_excel_cannot_use_xml_entities(outside):
    address, visits = outside
    for attack in (
        with_entity(f'SYSTEM "{address}"'),
        with_entity('SYSTEM "file:///etc/hosts"'),
        with_entity('"' + "B" * 10_000 + '"', uses=900),
        with_entity('"small"'),
    ):
        with pytest.raises(FileProblem, match="could not be read"):
            read_table(excel(attack), "a.xlsx")
    assert visits == []


def test_rows_outside_the_written_size_are_not_lost():
    content = excel(lambda text: text.replace("A1:B3", "A1:B2"))
    assert len(read_table(content, "a.xlsx").rows) == 2


def test_far_away_cells_do_not_fill_the_memory():
    far = '<row r="1048576"><c r="XFD1048576" t="str"><v>x</v></c></row></sheetData>'
    content = excel(lambda text: text.replace("</sheetData>", far))
    started = time.monotonic()
    read_table(content, "a.xlsx")
    assert time.monotonic() - started < 5


def test_a_hidden_first_sheet_is_not_read_in_secret():
    book, file = Workbook(), io.BytesIO()
    book.active.sheet_state = "hidden"
    for sheet, value in ((book.active, "hidden"), (book.create_sheet(), "seen")):
        sheet.append(["No", "Item"])
        sheet.append(["1", value])
    book.save(file)
    assert read_table(file.getvalue(), "a.xlsx").rows == [["1", "seen"]]


@pytest.mark.parametrize(
    ("content", "name"),
    [
        (excel(), "a.csv"),
        (CSV, "a.xlsx"),
        (excel(), "a.xlsm"),
        (b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj <</Type /Catalog>>\n\0\n", "a.csv"),
        (b"MZ\x90\0\x03\0\0\0", "a.csv"),
        (CSV, "a.csv.exe"),
    ],
)
def test_wrong_file_types_are_refused(content, name):
    with pytest.raises(FileProblem):
        read_table(content, name)


@pytest.mark.parametrize("mark", ["\x01", "\x1b[2J", "\uffff", "\u202e"])
def test_hidden_characters_are_refused(mark):
    with pytest.raises(FileProblem, match="hidden control character"):
        read_table(f"No,Item\n1,Ch{mark}air\n".encode(), "a.csv")


def test_very_long_cells_are_refused():
    with pytest.raises(FileProblem, match="Row 2 has a cell with more than"):
        read_table(b"No,Item\n1," + b"x" * 1001, "a.csv")


def test_formulas_are_never_run():
    formula = '=HYPERLINK("http://127.0.0.1/","x")'
    assert read_table(f"No;Item\n1;{formula}\n".encode(), "a.csv").rows == [["1", formula]]
    # Excel stores a formula with its last result. Without one the cell counts as empty.
    assert read_table(excel(rows=[("No", "Item"), ("1", "=1+1")]), "a.xlsx").rows == [["1", ""]]


# --- XML ---


@pytest.fixture(scope="module")
def rules():
    if not READY:
        pytest.skip("run `make data` first")
    return RuleChecker()


def test_invoice_xml_cannot_load_anything(rules, outside):
    address, visits = outside
    kind = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
    xml = f'<!DOCTYPE a [<!ENTITY x SYSTEM "{address}">]><Invoice xmlns="{kind}">&x;</Invoice>'
    for check in (rules.errors, rules.structure):
        with pytest.raises(ValueError, match="DOCTYPE"):
            check(xml)
    linked = f'<Invoice xmlns="{kind}" xmlns:i="http://www.w3.org/2001/XInclude"><i:include href='
    linked += f'"{address}"/></Invoice>'
    assert rules.errors(linked) and rules.structure(linked)
    assert visits == []


# --- Access: one customer must not reach another ---


@pytest.fixture
def web(flow):
    app.dependency_overrides[get_workflow] = lambda: flow
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def headers(flow, customer="acme", person="Asha"):
    return {"Authorization": f"Bearer {new_key(flow.store, customer, person)}"}


def export() -> bytes:
    return (OUT / "build/C01/export.csv").read_bytes()


def fill(path: str, customer: str, number: int) -> str:
    return re.sub(r"\{(?!customer)\w+\}", str(number), path).replace("{customer}", customer)


BODIES = {
    "confirm": {"revision": 1, "columns": []},
    "answers": {"revision": 1, "answers": [{"invoice": "1", "field": "iban", "value": "x"}]},
    "approve": {"revision": 1, "invoices": ["1"]},
}


def test_no_route_opens_without_the_right_key(web, flow):
    mine, other = headers(flow), headers(flow, "other")
    sent = web.post("/api/customers/acme/files?name=a.csv", content=export(), headers=mine)
    number, tried = sent.json()["id"], 0
    for route in api.routes:
        for method in route.methods:
            body = BODIES.get(route.path.rpartition("/")[2])

            def ask(customer, keys, method=method, path=route.path, body=body):
                url = fill(path, customer, number)
                extra = {"json": body} if body else {}
                extra["params"] = {"name": "a.csv"}
                return web.request(method, url, headers=keys, **extra)

            assert ask("acme", {}).status_code == 401
            assert ask("acme", {"Authorization": "Bearer wrong"}).status_code == 401
            assert ask("acme", other).status_code == 403
            if "{file_id}" in route.path:  # own customer name, but another customer's file
                reply = ask("other", other)
                assert reply.status_code == 404 or reply.json() == []
            tried += 1
    assert tried >= 13
    assert web.get("/api/customers/other/files", headers=other).json() == []


def test_every_api_route_is_behind_the_key_check():
    open_paths = {r for r in app.openapi()["paths"] if not r.startswith("/api/customers/")}
    assert open_paths == {"/health"}


def test_a_customer_delivers_only_its_own_invoices(web, flow):
    seen = []
    flow.deliver_due = lambda customer=None: seen.append(customer) or {}
    web.post("/api/customers/other/deliver", headers=headers(flow, "other"))
    assert seen == ["other"]


def test_the_key_decides_who_did_it(web, flow):
    mine = headers(flow, person="Asha")
    url = "/api/customers/acme/files?name=a.csv&person=Somebody"
    number = web.post(url, content=CSV, headers=mine).json()["id"]
    assert [e["actor"] for e in flow.events("acme", number)] == ["Asha"]
    for name in ("AI", "program", " program", "Saved mapping ", ""):
        with pytest.raises(ValueError):
            new_key(flow.store, "acme", name)


def test_a_removed_key_stops_working_and_keys_are_not_stored(web, flow):
    mine = headers(flow)
    key = mine["Authorization"].split()[1]
    with flow.store.connect() as db:
        assert key not in str(db.execute("SELECT * FROM access_keys").fetchall())
    assert web.get("/api/customers/acme/files", headers=mine).status_code == 200
    assert remove_keys(flow.store, "acme", "Asha") == 1
    assert web.get("/api/customers/acme/files", headers=mine).status_code == 401


# --- Harmful requests, and what leaks into answers, logs and the browser ---


def test_large_json_is_stopped(web, flow):
    body = b'{"x":"' + b"a" * 5_000_001 + b'"}'
    url = "/api/customers/acme/files/1/answers"
    reply = web.post(url, content=body, headers={"Content-Type": "application/json"})
    assert reply.status_code == 413


def test_strange_requests_get_a_clear_answer(web, flow):
    mine = headers(flow) | {"Content-Type": "application/json"}
    base = "/api/customers/acme"
    replies = [
        web.post(base + "/files?name=a%00.csv", content=CSV, headers=mine),
        web.get(base + "/files/99999999999999999999", headers=mine),
        web.post(base + "/files/1/answers", content=b"[" * 100_000, headers=mine),
        web.post(base + "/files/1/answers", content=b'{"revision":"\\ud800"}', headers=mine),
        web.post(
            base + "/files/1/answers",
            content=b'{"revision":1,"answers":[{"invoice":"1","field":"x","value":"a\\u0000"}]}',
            headers=mine,
        ),
        web.post(base + "/files/1/approve", content=b'{"revision":1e99}', headers=mine),
    ]
    assert {r.status_code for r in replies} <= {400, 404, 422}


def test_a_crash_shows_and_logs_no_contents(web, flow, caplog):
    def crash(customer):
        raise RuntimeError("Iban of Secret Ltd")

    flow.files = crash
    with caplog.at_level(logging.DEBUG):
        reply = web.get("/api/customers/acme/files", headers=headers(flow))
    assert reply.status_code == 500 and "Secret" not in reply.text
    assert "Secret" not in caplog.text and "RuntimeError" in caplog.text


def test_browser_rules_are_sent_and_no_secret_is_shown(web):
    page, description = web.get("/"), web.get("/openapi.json")
    assert page.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in page.headers["content-security-policy"]
    env = ROOT / ".env"
    for line in env.read_text().splitlines() if env.exists() else ():
        name, _, value = line.partition("=")
        if "PASSWORD" in name or "KEY" in name or "URL" in name:
            assert value not in page.text + description.text


def test_another_website_cannot_use_the_service(web):
    ask = {"Origin": "https://bad.example", "Access-Control-Request-Method": "POST",
           "Access-Control-Request-Headers": "authorization"}  # fmt: skip
    reply = web.options("/api/customers/acme/files", headers=ask)
    assert "access-control-allow-origin" not in reply.headers


# --- Limits ---


def test_too_many_requests_and_uploads_are_refused(web, flow, monkeypatch):
    mine = headers(flow)
    monkeypatch.setitem(access.LIMITS, "upload", (2, 3600))
    url = "/api/customers/acme/files?name=a.csv"
    codes = [web.post(url, content=CSV, headers=mine).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    monkeypatch.setitem(access.LIMITS, "request", (4, 60))
    codes = [web.get("/api/customers/acme/files", headers=mine).status_code for _ in range(2)]
    assert codes == [200, 429]


def test_a_limit_starts_again_after_its_time(flow, monkeypatch):
    monkeypatch.setitem(access.LIMITS, "ai", (1, 1))
    assert [access.allowed(flow.store, "acme", "ai") for _ in range(2)] == [True, False]
    time.sleep(1.1)
    assert access.allowed(flow.store, "acme", "ai")


class CountingModel(LanguageModel):
    """A stand-in for the AI that only counts how often it is asked."""

    def __init__(self, folder):
        super().__init__("fake", folder)
        self.asked = 0

    def call(self, request):
        self.asked += 1
        return {"stop_reason": "refusal", "content": []}


@pytest.mark.parametrize("what", ["ai", "ai, all customers"])
def test_ai_routes_stop_at_the_limit_and_work_goes_on(flow, tmp_path, monkeypatch, what):
    monkeypatch.setitem(access.LIMITS, what, (2, 3600))
    flow.model = CountingModel(tmp_path)
    number = flow.upload("acme", "a.csv", export(), "Asha")["id"]
    results = [flow.suggest("acme", number)["ai"] for _ in range(3)]
    assert flow.model.asked == 2
    assert results[1] == "used" and results[2].startswith("unavailable")
    with pytest.raises(Problem, match="fill in the columns yourself"):
        flow.repair("acme", number)
    assert flow.model.asked == 2


def test_only_one_ai_job_runs_at_a_time(flow, tmp_path):
    flow.model = CountingModel(tmp_path)
    number = flow.upload("acme", "a.csv", export(), "Asha")["id"]
    with flow.ai_turn("other"), pytest.raises(Problem, match="busy") as error:
        flow.suggest("acme", number)
    assert error.value.status == 429
    assert flow.suggest("acme", number)["ai"] == "used"  # the turn was given back


class SlowClient:
    """A stand-in for the paid service. No request leaves this computer."""

    def __init__(self, error=None):
        self.sent, self.error, self.messages = 0, error, types.SimpleNamespace(create=self.create)

    def create(self, **_):
        self.sent += 1
        time.sleep(0.05)
        if self.error:
            raise self.error
        answer = {"stop_reason": "end_turn", "content": [],
                  "usage": {"input_tokens": 100, "output_tokens": 1000}}  # fmt: skip
        return types.SimpleNamespace(to_dict=lambda: answer)


def ask_paid(model, number=0):
    try:
        model.send(max_tokens=1000, messages=[{"role": "user", "content": str(number)}])
    except AiUnavailable:
        pass


def test_parallel_calls_cannot_pass_the_spending_limit(tmp_path):
    client = SlowClient()
    model = PaidModel(client, limit_usd=0.05, folder=tmp_path)
    calls = [threading.Thread(target=ask_paid, args=(model, n)) for n in range(10)]
    for call in calls:
        call.start()
    for call in calls:
        call.join()
    assert client.sent >= 1
    assert model.spent == pytest.approx(client.sent * model.cost(100, 1000))
    assert model.spent <= 0.05


def test_a_limit_that_is_not_a_number_blocks_everything(tmp_path):
    client = SlowClient()
    ask_paid(PaidModel(client, limit_usd=float("nan"), folder=tmp_path))
    assert client.sent == 0


def test_a_lost_answer_counts_as_spent_but_a_refused_call_does_not(tmp_path):
    request = httpx.Request("POST", "http://test")
    lost = PaidModel(SlowClient(anthropic.APITimeoutError(request)), "claude-opus-5-6", 1, tmp_path)
    ask_paid(lost)
    assert lost.spent > 0
    refused = anthropic.RateLimitError(
        "x", response=httpx.Response(429, request=request), body=None
    )
    model = PaidModel(SlowClient(refused), "claude-opus-5-6", 1, tmp_path / "second")
    ask_paid(model)
    assert model.spent == pytest.approx(0)


# --- Hostile text on the whole path ---


def test_hostile_cell_text_stays_text(flow, rules):
    """Script, XML and formula text ends up in the invoice as plain letters, and nothing else."""
    attack = "<script>alert(1)</script> ]]> &x; =1+1 '; DROP TABLE files; --"
    key = load_answer_key("build", "C01")
    place = next(i for i, c in enumerate(key["columns"]) if c["fields"] == ["item_name"])
    table = read_table(export(), "a.csv")
    book, file = Workbook(), io.BytesIO()
    book.active.append(table.headers)
    for row in table.rows:
        book.active.append([*row[:place], attack, *row[place + 1 :]])
    for cell in (c for row in book.active.iter_rows() for c in row):
        cell.data_type = "s"
    book.save(file)
    number = flow.upload("acme", "a.xlsx", file.getvalue(), "Asha")["id"]
    shown = flow.suggest("acme", number)
    columns = [{k: c[k] for k in ("header", "fields", "part")} for c in key["columns"]]
    shown = flow.confirm("acme", number, shown["revision"], columns, [], "Asha")
    names = {line["name"] for i in shown["invoices"] if i["facts"] for line in i["facts"]["lines"]}
    assert names == {attack}
    with flow.store.connect() as db:
        for row in db.execute("SELECT xml FROM invoices WHERE xml IS NOT NULL"):
            assert "<script" not in row["xml"] and rules.errors(row["xml"]) == []
        assert db.execute("SELECT count(*) AS n FROM files").fetchone()["n"] == 1
    assert json.dumps(shown, default=str)


def test_the_database_refuses_changes_to_the_audit_trail(flow):
    flow.upload("acme", "a.csv", CSV, "Asha")
    for change in ("UPDATE events SET actor = 'x'", "DELETE FROM events", "TRUNCATE events"):
        with flow.store.connect() as db, pytest.raises(psycopg.Error, match="cannot be changed"):
            db.execute(change)
