"""The web API. Open /docs in a browser to try every route.

There is no login yet. Until Phase 7 this runs on your own computer only.
"""

import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi import Path as InPath
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .llm import from_environment
from .reader import MAX_BYTES, FileProblem
from .store import Store
from .workflow import Problem, Workflow

logging.basicConfig(format="%(message)s")
logging.getLogger("bijakvidhi").setLevel(logging.INFO)  # other libraries log addresses with names
app = FastAPI(title="BijakVidhi", description=__doc__)
PAGE = Path(__file__).parent / "static/index.html"

Customer = Annotated[str, InPath(pattern="^[a-z0-9-]{1,60}$")]
Person = Annotated[str, Field(min_length=1, max_length=100)]
Text = Annotated[str, Field(max_length=500)]


class Column(BaseModel):
    header: Text
    fields: list[Text] = Field(max_length=2)
    part: int | None = Field(None, ge=1, le=2)


class Word(BaseModel):
    field: Text
    word: Text
    code: Text


class Confirm(BaseModel):
    person: Person
    revision: int
    columns: list[Column] = Field(max_length=200)
    words: list[Word] = Field([], max_length=200)


class Answer(BaseModel):
    invoice: Text
    field: Text
    line: Text = ""
    value: Text


class Answers(BaseModel):
    person: Person
    revision: int
    answers: list[Answer] = Field(min_length=1, max_length=500)


class Approve(BaseModel):
    person: Person
    revision: int
    invoices: list[Text] = Field(min_length=1, max_length=1000)


class ByPerson(BaseModel):
    person: Person


START = Lock()


@lru_cache
def start_workflow() -> Workflow:
    store = Store(os.environ["DATABASE_URL"])
    store.create_tables()
    return Workflow(store, from_environment())


def get_workflow() -> Workflow:
    with START:  # the first requests may arrive together, but only one should do the start
        return start_workflow()


Flow = Annotated[Workflow, Depends(get_workflow)]


@app.exception_handler(Problem)
def show_problem(_: Request, problem: Problem) -> JSONResponse:
    return JSONResponse({"detail": str(problem)}, problem.status)


@app.exception_handler(FileProblem)
def show_file_problem(_: Request, problem: FileProblem) -> JSONResponse:
    return JSONResponse({"detail": str(problem)}, 422)


@app.exception_handler(psycopg.OperationalError)
def show_database_problem(_: Request, __: psycopg.OperationalError) -> JSONResponse:
    return JSONResponse({"detail": "The database is not available. Nothing was changed."}, 503)


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(PAGE)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


async def read_body(request: Request) -> bytes:
    """Stop reading as soon as a file is too large, instead of holding all of it."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_BYTES:
            raise FileProblem("The file is larger than 5 MB.")
    return bytes(content)


BASE = "/api/customers/{customer}"


@app.post(BASE + "/files")
def upload(
    customer: Customer, name: str, person: str, flow: Flow,
    content: Annotated[bytes, Depends(read_body)],
) -> dict:  # fmt: skip
    """Send the file itself as the request body."""
    if not 1 <= len(person) <= 100 or len(name) > 200:
        raise Problem("Give a person and a file name.")
    return flow.upload(customer, name, content, person)


@app.get(BASE + "/files")
def files(customer: Customer, flow: Flow) -> list[dict]:
    return flow.files(customer)


@app.get(BASE + "/files/{file_id}")
def show(customer: Customer, file_id: int, flow: Flow) -> dict:
    return flow.show(customer, file_id)


@app.get(BASE + "/files/{file_id}/events")
def events(customer: Customer, file_id: int, flow: Flow) -> list[dict]:
    """Who or what changed each value, from what, to what, and when."""
    return flow.events(customer, file_id)


@app.post(BASE + "/files/{file_id}/suggest")
def suggest(customer: Customer, file_id: int, flow: Flow) -> dict:
    """Suggest a field for every column. With local AI this can take over a minute."""
    return flow.suggest(customer, file_id)


@app.post(BASE + "/files/{file_id}/repair")
def repair(customer: Customer, file_id: int, flow: Flow) -> dict:
    """Let the repair agent propose more. Nothing counts until a person confirms it."""
    return flow.repair(customer, file_id)


@app.post(BASE + "/files/{file_id}/confirm")
def confirm(customer: Customer, file_id: int, body: Confirm, flow: Flow) -> dict:
    columns, words = body.model_dump()["columns"], body.model_dump()["words"]
    return flow.confirm(customer, file_id, body.revision, columns, words, body.person)


@app.post(BASE + "/files/{file_id}/answers")
def answers(customer: Customer, file_id: int, body: Answers, flow: Flow) -> dict:
    given = body.model_dump()["answers"]
    return flow.answer(customer, file_id, body.revision, given, body.person)


@app.post(BASE + "/files/{file_id}/approve")
def approve(customer: Customer, file_id: int, body: Approve, flow: Flow) -> dict:
    return flow.approve(customer, file_id, body.revision, body.invoices, body.person)


@app.get(BASE + "/mappings")
def mappings(customer: Customer, flow: Flow) -> list[dict]:
    return flow.mappings(customer)


@app.post(BASE + "/mappings/{version}/restore")
def restore(customer: Customer, version: int, body: ByPerson, flow: Flow) -> dict:
    return {"version": flow.restore(customer, version, body.person)}


@app.post(BASE + "/invoices/{invoice_id}/retry")
def retry(customer: Customer, invoice_id: int, body: ByPerson, flow: Flow) -> dict:
    flow.retry(customer, invoice_id, body.person)
    return {"status": "waiting for delivery"}


@app.get(BASE + "/monitoring")
def monitoring(customer: Customer, flow: Flow) -> dict:
    return flow.monitoring(customer)


@app.post("/api/deliver")
def deliver(flow: Flow) -> dict:
    """Send approved invoices to the MOCK network. No invoice leaves this computer."""
    return flow.deliver_due()
