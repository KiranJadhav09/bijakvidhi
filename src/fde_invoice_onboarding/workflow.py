"""The path of a file: uploaded -> mapped, and of each invoice in it:

    needs review -> approved -> validated -> delivered
                                          -> failed (may be tried again unless rejected)

Only a named person can approve. AI can only suggest, and code checks everything.
"""

import hashlib
import json
import logging
import time
from contextlib import contextmanager
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from threading import Lock

import psycopg
from psycopg.types.json import Jsonb

from .access import allowed
from .agent import repair
from .checker import CheckerProcess
from .convert import Style, Unclear, read_value, to_records
from .delivery import MockNetwork, Rejected, TryLater
from .explain import explain
from .fields import FIELDS
from .knowledge import Knowledge
from .llm import AiUnavailable, LanguageModel
from .matcher import full_system, load_confidence
from .matching import Match, column_values, match_exact, match_fuzzy, value_score
from .reader import Table, read_table
from .repair import CODES, DraftFile, understood
from .store import Store
from .suggest import joined_address
from .ubl import to_ubl

MAX_ATTEMPTS = 5
log = logging.getLogger("bijakvidhi")


class Problem(Exception):
    """Something the person can act on. `status` is the HTTP code."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def record(what: str, file_id: int | None = None, **numbers: float) -> None:
    """Write one log line. It takes only numbers, so invoice contents cannot get in."""
    numbers = {name: round(float(value), 2) for name, value in numbers.items()}
    log.info(json.dumps({"event": what, "file": file_id} | numbers))


class Workflow:
    def __init__(self, store: Store, model: LanguageModel, checker=None, knowledge=None):
        self.store, self.model = store, model
        self.checker = checker or CheckerProcess()
        self.knowledge = knowledge or Knowledge()
        self.network = MockNetwork(store)
        self.confidence = load_confidence()
        self.ai_lock = Lock()
        self.first_wait = 30  # seconds before the second delivery attempt, then twice as long

    @contextmanager
    def ai_turn(self, customer: str):
        """Every use of AI goes through here: one at a time, and a limited number of times."""
        if self.model.model == "none":
            raise AiUnavailable("AI is switched off.")
        if not self.ai_lock.acquire(blocking=False):
            raise Problem("AI is busy with another file. Try again in a few minutes.", 429)
        try:
            for who, what in ((customer, "ai"), ("everyone", "ai, all customers")):
                if not allowed(self.store, who, what):
                    record("AI limit reached")
                    raise AiUnavailable("The AI limit is reached.")
            yield
        finally:
            self.ai_lock.release()

    # --- Reading ---

    def get(self, db, customer: str, file_id: int, revision: int | None = None) -> dict:
        """Lock the file, so two people cannot change it at the same moment."""
        file = db.execute(
            "SELECT * FROM files WHERE id = %s AND customer = %s FOR UPDATE", (file_id, customer)
        ).fetchone()
        if not file:
            raise Problem("This file does not exist.", 404)
        if revision is not None and revision != file["revision"]:
            raise Problem("This file changed in the meantime. Load it again.", 409)
        return file

    def show(self, customer: str, file_id: int) -> dict:
        with self.store.connect() as db:
            file = self.get(db, customer, file_id)
            file["invoices"] = db.execute(
                "SELECT id, number, state, issues, facts, approved_by, attempts, receipt, "
                "last_error, rejected FROM invoices WHERE file_id = %s ORDER BY number",
                (file_id,),
            ).fetchall()
        file["row_count"] = len(file.pop("rows"))
        return file

    def files(self, customer: str) -> list[dict]:
        with self.store.connect() as db:
            return db.execute(
                "SELECT id, name, state, warning, created_at FROM files WHERE customer = %s "
                "ORDER BY id DESC LIMIT 100",
                (customer,),
            ).fetchall()

    def events(self, customer: str, file_id: int) -> list[dict]:
        with self.store.connect() as db:
            return db.execute(
                "SELECT * FROM events WHERE customer = %s AND file_id = %s ORDER BY id",
                (customer, file_id),
            ).fetchall()

    def add_event(self, db, file: dict, actor: str, action: str, **details: str) -> None:
        row = {"customer": file["customer"], "file_id": file["id"], "actor": actor,
               "action": action} | details  # fmt: skip
        names = ", ".join(row)
        marks = ", ".join(["%s"] * len(row))
        db.execute(f"INSERT INTO events ({names}) VALUES ({marks})", list(row.values()))

    # --- 1. Upload ---

    def upload(self, customer: str, name: str, content: bytes, person: str) -> dict:
        if not allowed(self.store, customer, "upload"):
            raise Problem("Too many uploads. Try again in an hour.", 429)
        table = read_table(content, name)
        digest = hashlib.sha256(content).hexdigest()
        with self.store.connect() as db:
            file = db.execute(
                "INSERT INTO files (customer, name, sha256, headers, rows) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (customer, sha256) DO NOTHING "
                "RETURNING id, customer",
                (customer, name, digest, Jsonb(table.headers), Jsonb(table.rows)),
            ).fetchone()
            if not file:
                known = db.execute(
                    "SELECT id FROM files WHERE customer = %s AND sha256 = %s", (customer, digest)
                ).fetchone()
                record("file repeated", known["id"])
                return {"id": known["id"], "already_uploaded": True}
            self.add_event(db, file, person, "file uploaded", new=name)
        record("file uploaded", file["id"], rows=len(table.rows), columns=len(table.headers))
        return {"id": file["id"], "already_uploaded": False}

    # --- 2. Suggest a field for every column ---

    def suggest(self, customer: str, file_id: int) -> dict:
        """Use the saved mapping if it still fits. Otherwise ask AI, or similar names without AI."""
        with self.store.connect() as db:
            file = self.get(db, customer, file_id)
            saved = self.newest_mapping(db, customer)
        if file["state"] != "uploaded":
            raise Problem("The columns of this file are already confirmed.", 409)
        table = Table(file["headers"], file["rows"])
        warning, columns, words, ai, seconds, cost = "", [], [], "not used", 0.0, 0.0
        old = {c["header"]: c for c in saved["columns"]} if saved else {}
        if saved:
            words = saved["words"]
            warning = compare_headers(list(old), table.headers)
            odd = [h for h in table.headers if h in old and not still_fits(table, old[h])]
            if odd:
                warning += f" The values changed in: {', '.join(odd)}."
        if saved and not warning:
            columns = [old[h] | {"sure": True, "source": "saved mapping"} for h in table.headers]
        else:
            started, spent = time.monotonic(), getattr(self.model, "spent", 0.0)
            try:  # no database lock is held here, because this can take minutes
                with self.ai_turn(customer):
                    guesses, sure = full_system(table, self.model, self.confidence)
                ai = "used"
            except AiUnavailable:
                guesses = sure = match_fuzzy(table)
                ai = "unavailable, so similar names were used"
            seconds = time.monotonic() - started
            cost = getattr(self.model, "spent", 0.0) - spent
            columns = describe(table, guesses, sure, ai)
            keep = [h for h in table.headers if h in old and still_fits(table, old[h])]
            columns = put_saved_first(columns, {h: old[h] for h in keep})
        suggestion = {"columns": columns, "words": words, "questions": []}
        with self.store.connect() as db:
            file = self.get(db, customer, file_id, file["revision"])
            db.execute(
                "UPDATE files SET suggestion = %s, warning = %s, ai = %s, ai_seconds = %s, "
                "ai_cost_usd = %s, revision = revision + 1 WHERE id = %s",
                (Jsonb(suggestion), warning.strip(), ai, seconds, cost, file_id),
            )
            if warning:
                self.add_event(db, file, "program", "columns changed", new=warning.strip())
            if saved and not warning:  # a person already approved exactly these columns
                file = self.get(db, customer, file_id)
                self.save_mapping(db, file, columns, words, "saved mapping", saved["version"])
        asked = sum(not c["sure"] for c in columns)
        record("columns suggested", file_id, seconds=seconds, asked=asked, columns=len(columns))
        return self.show(customer, file_id)

    def repair(self, customer: str, file_id: int) -> dict:
        """Let the agent propose more on a draft copy. A person still has to confirm it."""
        with self.store.connect() as db:
            file = self.get(db, customer, file_id)
        if file["state"] != "uploaded" or not file["suggestion"]:
            raise Problem("Ask for suggestions first, and repair before confirming.", 409)
        suggestion = file["suggestion"]
        sure = [
            Match(c["header"], c["fields"] if c["sure"] else [], part=c["part"])
            for c in suggestion["columns"]
        ]
        words = {(w["field"], w["word"]): w["code"] for w in suggestion["words"]}
        table = Table(file["headers"], file["rows"])
        draft = DraftFile(table, sure, self.checker, words)
        started, spent = time.monotonic(), getattr(self.model, "spent", 0.0)
        try:
            with self.ai_turn(customer):
                run = repair(draft, self.model, self.knowledge)
        except AiUnavailable:
            run = None
        if not run or run.unavailable:
            raise Problem("AI is not available. You can still fill in the columns yourself.", 503)
        for column, before, after in zip(suggestion["columns"], sure, draft.mapping, strict=True):
            if after.fields != before.fields:
                column |= {"fields": after.fields, "part": None, "source": "repair agent"}
        suggestion["words"] = [
            {"field": f, "word": w, "code": code} for (f, w), code in draft.translations.items()
        ]
        suggestion["questions"] = run.questions
        seconds = time.monotonic() - started
        with self.store.connect() as db:
            file = self.get(db, customer, file_id, file["revision"])
            db.execute(
                "UPDATE files SET suggestion = %s, revision = revision + 1, "
                "ai_seconds = ai_seconds + %s, ai_cost_usd = ai_cost_usd + %s WHERE id = %s",
                (Jsonb(suggestion), seconds, getattr(self.model, "spent", 0.0) - spent, file_id),
            )
            for change in draft.changes:
                old, new = change.get("column") or change["word"], change.get("code", "")
                self.add_event(db, file, "AI", f"proposed: {change['change']}",
                               field=change["field"], old=old, new=new)  # fmt: skip
        record("agent finished", file_id, seconds=seconds, steps=len(run.steps),
               changes=len(draft.changes), blocked=run.refused)  # fmt: skip
        return self.show(customer, file_id)

    # --- 3. A person confirms the columns ---

    def confirm(self, customer, file_id, revision, columns, words, person) -> dict:
        with self.store.connect() as db:
            file = self.get(db, customer, file_id, revision)
            if not file["suggestion"]:
                raise Problem("Ask for suggestions first.", 409)
            started = db.execute(
                "SELECT 1 FROM invoices WHERE file_id = %s AND state <> 'needs review'", (file_id,)
            ).fetchone()
            if started:
                raise Problem("An invoice of this file is already approved.", 409)
            check_mapping(Table(file["headers"], file["rows"]), columns, words)
            self.save_mapping(db, file, columns, words, person)
        record("columns confirmed", file_id)
        return self.show(customer, file_id)

    def save_mapping(self, db, file, columns, words, actor, version=None) -> None:
        suggested = {c["header"]: c for c in file["suggestion"]["columns"]}
        columns = [
            {"header": c["header"], "fields": c["fields"], "part": c["part"]} for c in columns
        ]
        for column in columns:
            guess = suggested[column["header"]]
            self.add_event(
                db, file, actor, "column matched", field="+".join(column["fields"]),
                old=f"{guess['source']}: {'+'.join(guess['fields'])}", new=column["header"],
            )  # fmt: skip
        for word in words:
            self.add_event(db, file, actor, "word translated", field=word["field"],
                           old=word["word"], new=word["code"])  # fmt: skip
        if version is None:
            version = self.new_version(db, file["customer"], columns, words, "confirmed", actor)
        db.execute(
            "UPDATE files SET state = 'mapped', columns = %s, words = %s, mapping_version = %s "
            "WHERE id = %s",
            (Jsonb(columns), Jsonb(words), version, file["id"]),
        )
        self.rebuild(db, file | {"columns": columns, "words": words})

    def newest_mapping(self, db, customer: str) -> dict | None:
        return db.execute(
            "SELECT * FROM mappings WHERE customer = %s ORDER BY version DESC LIMIT 1", (customer,)
        ).fetchone()

    def new_version(self, db, customer, columns, words, note, person) -> int:
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (customer,))  # one at a time
        newest = self.newest_mapping(db, customer)
        if newest and (newest["columns"], newest["words"]) == (columns, words):
            return newest["version"]
        version = newest["version"] + 1 if newest else 1
        db.execute(
            "INSERT INTO mappings (customer, version, columns, words, note, made_by) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (customer, version, Jsonb(columns), Jsonb(words), note, person),
        )
        return version

    def mappings(self, customer: str) -> list[dict]:
        with self.store.connect() as db:
            return db.execute(
                "SELECT * FROM mappings WHERE customer = %s ORDER BY version DESC", (customer,)
            ).fetchall()

    def restore(self, customer: str, version: int, person: str) -> int:
        """Undo: copy an older version to the top. Nothing is erased, and old files stay as is."""
        with self.store.connect() as db:
            old = db.execute(
                "SELECT * FROM mappings WHERE customer = %s AND version = %s", (customer, version)
            ).fetchone()
            if not old:
                raise Problem("This mapping version does not exist.", 404)
            new = self.new_version(
                db, customer, old["columns"], old["words"], f"restored version {version}", person
            )
            self.add_event(db, {"customer": customer, "id": None}, person, "mapping restored",
                           old=str(version), new=str(new))  # fmt: skip
        return new

    # --- 4. Build the invoices and collect the open questions ---

    def rebuild(self, db, file: dict) -> None:
        table = Table(file["headers"], file["rows"])
        mapping = [Match(c["header"], c["fields"], part=c["part"]) for c in file["columns"]]
        words = {(w["field"], w["word"]): w["code"] for w in file["words"]}
        answers = {(a["invoice"], a["field"], a["line"]): a["value"] for a in file["answers"]}
        drafts = DraftFile(table, mapping, self.checker, words).drafts(answers)
        numbers = [draft.number for draft in drafts]
        taken = {
            row["number"]
            for row in db.execute(
                "SELECT number FROM invoices WHERE customer = %s AND file_id <> %s "
                "AND state <> 'needs review' AND NOT rejected AND number = ANY(%s)",
                (file["customer"], file["id"], numbers),
            )
        }
        db.execute(
            "DELETE FROM invoices WHERE file_id = %s AND state = 'needs review' "
            "AND number <> ALL(%s)",
            (file["id"], numbers),
        )
        for draft in drafts:
            issues = [asdict(issue) for issue in draft.issues]
            xml = to_ubl(draft.invoice) if draft.ready else None
            if xml:
                for failure in self.checker.errors(xml):
                    plain = explain(failure, mapping)
                    issues.append(question("official rule", plain.text, rule=plain.rule))
                for message in self.checker.structure(xml):
                    issues.append(question("wrong structure", message))
            if draft.number in taken:
                text = "An invoice with this number was already approved from another file."
                issues.append(question("repeated invoice", text))
            if not draft.number:
                issues.append(question("missing value", "These rows have no invoice number."))
            ready = xml is not None and all(issue["safe"] for issue in issues)
            facts = Jsonb(show_facts(draft.invoice)) if draft.invoice else None
            db.execute(
                "INSERT INTO invoices (file_id, customer, number, ready_at_first, issues, facts, "
                "xml) VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (file_id, number) "
                "DO UPDATE SET issues = excluded.issues, facts = excluded.facts, "
                "xml = excluded.xml WHERE invoices.state = 'needs review'",
                (file["id"], file["customer"], draft.number, ready, Jsonb(issues), facts,
                 xml if ready else None),
            )  # fmt: skip
        db.execute("UPDATE files SET revision = revision + 1 WHERE id = %s", (file["id"],))

    def answer(self, customer, file_id, revision, answers: list[dict], person: str) -> dict:
        """Take a person's answers. Only an open question can be answered."""
        with self.store.connect() as db:
            file = self.get(db, customer, file_id, revision)
            rows = db.execute(
                "SELECT number, issues FROM invoices WHERE file_id = %s AND state = 'needs review'",
                (file_id,),
            )
            open_questions = {
                (row["number"], issue["field"], issue["line"]): issue
                for row in rows
                for issue in row["issues"]
                if not issue["safe"] and issue["field"]
            }
            known = {(a["invoice"], a["field"], a["line"]): a for a in file["answers"]}
            for given in answers:
                key = given["invoice"], given["field"], given["line"]
                if key not in open_questions and key not in known or key[1] == "line_id":
                    raise Problem(f"There is no open question about {given['field']} here.")
                value = check_answer(given["field"], given["value"])
                before = known[key]["value"] if key in known else open_questions[key]["before"]
                known[key] = given | {"value": value}
                self.add_event(db, file, person, "question answered", invoice=key[0],
                               field=key[1], line=key[2], old=before, new=value)  # fmt: skip
            file["answers"] = list(known.values())
            db.execute(
                "UPDATE files SET answers = %s WHERE id = %s", (Jsonb(file["answers"]), file_id)
            )
            self.rebuild(db, file)
        record("questions answered", file_id, answers=len(answers))
        return self.show(customer, file_id)

    # --- 5. A person approves, then the official rules run once more ---

    def approve(self, customer, file_id, revision, numbers: list[str], person: str) -> dict:
        try:
            with self.store.connect() as db:
                file = self.get(db, customer, file_id, revision)
                for number in dict.fromkeys(numbers):
                    self.approve_one(db, file, number, person)
                db.execute("UPDATE files SET revision = revision + 1 WHERE id = %s", (file_id,))
        except psycopg.errors.UniqueViolation as error:
            raise Problem("An invoice with this number was already approved.", 409) from error
        record("invoices approved", file_id, invoices=len(set(numbers)))
        return self.show(customer, file_id)

    def approve_one(self, db, file: dict, number: str, person: str) -> None:
        invoice = db.execute(
            "SELECT * FROM invoices WHERE file_id = %s AND number = %s FOR UPDATE",
            (file["id"], number),
        ).fetchone()
        if not invoice:
            raise Problem(f"Invoice {number} is not in this file.", 404)
        if invoice["state"] != "needs review" or not invoice["xml"]:
            raise Problem(f"Invoice {number} is not ready for approval.", 409)
        for issue in invoice["issues"]:  # safe repairs become final with the approval
            if issue["before"] and issue["before"] == issue["suggestion"]:
                continue  # a person's answer in standard form, which is already recorded
            action = "removed repeated rows" if issue["kind"] == "duplicate row" else issue["kind"]
            self.add_event(db, file, "program", action, invoice=number, field=issue["field"],
                           line=issue["line"], old=issue["before"],
                           new=issue["suggestion"])  # fmt: skip
        db.execute(
            "UPDATE invoices SET state = 'approved', approved_by = %s WHERE id = %s",
            (person, invoice["id"]),
        )
        self.add_event(db, file, person, "approved", invoice=number)
        failures = self.checker.errors(invoice["xml"])
        if failures or self.checker.structure(invoice["xml"]):
            rule = failures[0].rule if failures else "structure"
            db.execute(
                "UPDATE invoices SET state = 'failed', rejected = true, last_error = %s "
                "WHERE id = %s",
                (f"Failed the final check: {rule}", invoice["id"]),
            )
            self.add_event(db, file, "program", "failed the final check", invoice=number, rule=rule)
            return
        db.execute(
            "UPDATE invoices SET state = 'validated', next_try = now() WHERE id = %s",
            (invoice["id"],),
        )
        self.add_event(db, file, "program", "passed the official rules", invoice=number)

    # --- 6. Deliver to the mock network ---

    def deliver_due(self, customer: str | None = None, limit: int = 100) -> dict:
        """Send what is waiting, for one customer or for all. Two workers never send twice."""
        count = {"delivered": 0, "waiting": 0, "failed": 0}
        for _ in range(limit):
            with self.store.connect() as db:
                invoice = db.execute(
                    "SELECT * FROM invoices WHERE state = 'validated' AND next_try <= now() "
                    "AND customer = coalesce(%s, customer) "
                    "ORDER BY next_try LIMIT 1 FOR UPDATE SKIP LOCKED",
                    (customer,),
                ).fetchone()
                if not invoice:
                    break
                count[self.deliver_one(db, invoice)] += 1
        record("delivery round", **count)
        return count

    def deliver_one(self, db, invoice: dict) -> str:
        attempt = invoice["attempts"] + 1
        key = hashlib.sha256(
            json.dumps([invoice["customer"], invoice["number"]]).encode()
        ).hexdigest()
        file = {"customer": invoice["customer"], "id": invoice["file_id"]}
        receipt, error, wait, rejected = None, "", None, False
        try:
            receipt = self.network.send(key, invoice["xml"], attempt)
            result, state = "delivered", "delivered"
        except TryLater as problem:
            error, last = str(problem), attempt >= MAX_ATTEMPTS
            result, state = ("failed", "failed") if last else ("waiting", "validated")
            wait = timedelta(seconds=self.first_wait * 2 ** (attempt - 1))
        except Rejected as problem:
            error, result, state, rejected = str(problem), "failed", "failed", True
        db.execute(
            "UPDATE invoices SET state = %s, attempts = %s, receipt = %s, last_error = %s, "
            "rejected = %s, next_try = now() + %s WHERE id = %s",
            (state, attempt, receipt, error, rejected, wait, invoice["id"]),
        )
        action = {"delivered": "delivered (mock)", "waiting": "delivery will be tried again",
                  "failed": "delivery failed"}[result]  # fmt: skip
        self.add_event(db, file, "program", action, invoice=invoice["number"],
                       old=f"attempt {attempt}", new=receipt or error)  # fmt: skip
        return result

    def retry(self, customer: str, invoice_id: int, person: str) -> None:
        """Try a failed delivery again. The key stays the same, so it cannot arrive twice."""
        with self.store.connect() as db:
            invoice = db.execute(
                "UPDATE invoices SET state = 'validated', attempts = 0, next_try = now() "
                "WHERE id = %s AND customer = %s AND state = 'failed' AND NOT rejected "
                "RETURNING file_id, number",
                (invoice_id, customer),
            ).fetchone()
            if not invoice:
                raise Problem("Only an invoice that ran out of attempts can be tried again.", 409)
            file = {"customer": customer, "id": invoice["file_id"]}
            self.add_event(db, file, person, "delivery restarted", invoice=invoice["number"])

    # --- Monitoring ---

    def monitoring(self, customer: str) -> dict:
        with self.store.connect() as db:
            files = db.execute(
                "SELECT count(*) AS files, coalesce(sum(ai_seconds), 0) AS ai_seconds, "
                "coalesce(sum(ai_cost_usd), 0) AS ai_cost_usd, "
                "count(*) FILTER (WHERE ai LIKE 'unavailable%%') AS files_without_ai, "
                "count(*) FILTER (WHERE warning <> '') AS files_with_changed_columns "
                "FROM files WHERE customer = %s",
                (customer,),
            ).fetchone()
            invoices = db.execute(
                "SELECT count(*) AS invoices, avg(ready_at_first::int)::float AS ready_at_first, "
                "count(*) FILTER (WHERE state = 'failed') AS failed, "
                "count(*) FILTER (WHERE state = 'delivered') AS delivered, "
                "coalesce(sum(attempts), 0) AS delivery_attempts FROM invoices WHERE customer = %s",
                (customer,),
            ).fetchone()
            columns = db.execute(
                "SELECT avg((NOT (c->>'sure')::boolean)::int)::float AS columns_sent_to_review "
                "FROM files, jsonb_array_elements(suggestion->'columns') c WHERE customer = %s",
                (customer,),
            ).fetchone()
        return files | invoices | columns


# --- Small helpers ---


def question(kind: str, message: str, rule: str = "") -> dict:
    return {"kind": kind, "message": message, "rule": rule, "field": "", "line": "",
            "before": "", "suggestion": "", "safe": False}  # fmt: skip


def compare_headers(old: list[str], new: list[str]) -> str:
    added, gone = [h for h in new if h not in old], [h for h in old if h not in new]
    parts = [f"New columns: {', '.join(added)}."] if added else []
    return " ".join(parts + ([f"Missing columns: {', '.join(gone)}."] if gone else []))


def still_fits(table: Table, column: dict) -> bool:
    """False if a known column now holds a different kind of value, such as text for a date."""
    if len(column["fields"]) != 1 or column["part"] or column["fields"][0] in CODES:
        return True
    values = column_values(table, table.headers.index(column["header"]))
    return value_score(values, column["fields"][0]) >= 0.5


def describe(table: Table, guesses, sure, ai: str) -> list[dict]:
    result = []
    for guess, match, exact in zip(guesses, sure, match_exact(table), strict=True):
        source = "AI" if ai == "used" else "similar name"
        if exact.fields and exact.fields == (match.fields or guess.fields):
            source = "known name"
        chosen = match if match.fields else guess
        result.append({"header": match.header, "fields": chosen.fields, "part": chosen.part,
                       "sure": bool(match.fields), "source": source})  # fmt: skip
    return result


def put_saved_first(columns: list[dict], saved: dict[str, dict]) -> list[dict]:
    """A person confirmed these before, so no new guess may claim the same field."""
    taken = {field for column in saved.values() for field in column["fields"]}
    result = []
    for column in columns:
        if column["header"] in saved:
            column = saved[column["header"]] | {"sure": True, "source": "saved mapping"}
        elif taken & set(column["fields"]):
            column = column | {"fields": [], "part": None, "sure": False}
        result.append(column)
    return result


def check_mapping(table: Table, columns: list[dict], words: list[dict]) -> None:
    if [c["header"] for c in columns] != table.headers:
        raise Problem("The list must name every column of the file, in order.")
    for index, column in enumerate(columns):
        fields = column["fields"]
        if not set(fields) <= set(FIELDS) or len(fields) > 2:
            raise Problem(f"Column {column['header']} has an unknown field.")
        if len(fields) == 2 and not joined_address(fields, column_values(table, index)):
            raise Problem(f"Column {column['header']} can hold only one field.")
    if not any("invoice_number" in c["fields"] for c in columns):
        raise Problem("Choose the column with the invoice number.")
    matches = [Match(c["header"], c["fields"], part=c["part"]) for c in columns]
    try:
        to_records(table, matches)
    except ValueError as error:
        raise Problem(f"{error}.") from error
    for word in words:  # a saved word may be missing from this file, which is fine
        if word["code"] not in CODES.get(word["field"], ()):
            raise Problem(f"“{word['word'][:40]}” cannot be translated to that code.")
        if understood(word["field"], word["word"]):
            raise Problem(f"“{word['word'][:40]}” already has a fixed meaning.")


def check_answer(field: str, text: str) -> str:
    """Return the answer in one standard form, or say why it cannot be used."""
    if not text.strip():
        raise Problem("An answer cannot be empty.")
    try:
        value, _ = read_value(field, text.strip(), {}, Style(None, "."))
    except Unclear as problem:
        raise Problem(problem.message) from problem
    if isinstance(value, Decimal) and value.as_tuple().exponent == -3:
        return f"{value}0"  # 1.500 could be read as 1500 in some files, but 1.5000 cannot
    return str(value)


def show_facts(invoice) -> dict:
    facts = asdict(invoice)
    facts |= {"total_net": invoice.net, "total_tax": invoice.tax, "total_gross": invoice.gross}
    return json.loads(json.dumps(facts, default=str))
