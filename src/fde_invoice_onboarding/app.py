"""The web API. Open /docs in a browser to try every route.

Every customer route needs an access key (`make key`). Press "Authorize" in /docs to enter it.
The key decides the customer and the person, so neither can be made up.
"""

import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi import Path as InPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, Field

from .access import allowed, owner
from .guard import Guard
from .llm import from_environment
from .reader import HIDDEN, FileProblem
from .store import Store
from .workflow import Problem, Workflow

logging.basicConfig(format="%(message)s")
logging.getLogger("bijakvidhi").setLevel(logging.INFO)  # other libraries log addresses with names
app = FastAPI(title="BijakVidhi", description=__doc__)
app.add_middleware(Guard)
PAGE = Path(__file__).parent / "static/index.html"


def visible(text: str) -> str:
    if HIDDEN.search(text):
        raise ValueError("hidden control characters are not allowed")
    return text


Customer = Annotated[str, InPath(pattern="^[a-z0-9-]{1,60}$")]
Text = Annotated[str, Field(max_length=1000), AfterValidator(visible)]
Number = Annotated[int, Field(ge=0, lt=2**31)]
FileId = Annotated[int, InPath(ge=0, lt=2**63)]
Version = Annotated[int, InPath(ge=0, lt=2**31)]


class Column(BaseModel):
    header: Text
    fields: list[Text] = Field(max_length=2)
    part: int | None = Field(None, ge=1, le=2)


class Word(BaseModel):
    field: Text
    word: Text
    code: Text


class Confirm(BaseModel):
    revision: Number
    columns: list[Column] = Field(max_length=200)
    words: list[Word] = Field([], max_length=200)


class Answer(BaseModel):
    invoice: Text
    field: Text
    line: Text = ""
    value: Text


class Answers(BaseModel):
    revision: Number
    answers: list[Answer] = Field(min_length=1, max_length=500)


class Approve(BaseModel):
    revision: Number
    invoices: list[Text] = Field(min_length=1, max_length=1000)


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
Key = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def check_key(customer: Customer, key: Key, flow: Flow) -> str:
    """Return the person this key belongs to. Every customer route runs this first."""
    who = owner(flow.store, key.credentials) if key else None
    if not who:
        raise Problem("A valid access key is needed.", 401)
    if who["customer"] != customer:
        raise Problem("This key does not open this customer.", 403)
    if not allowed(flow.store, f"{customer}/{who['person']}", "request"):
        raise Problem("Too many requests. Wait a minute.", 429)
    return who["person"]


Person = Annotated[str, Depends(check_key)]


@app.exception_handler(Problem)
def show_problem(_: Request, problem: Problem) -> JSONResponse:
    return JSONResponse({"detail": str(problem)}, problem.status)


@app.exception_handler(FileProblem)
def show_file_problem(_: Request, problem: FileProblem) -> JSONResponse:
    return JSONResponse({"detail": str(problem)}, 422)


@app.exception_handler(RequestValidationError)
def show_wrong_input(_: Request, error: RequestValidationError) -> JSONResponse:
    """Say what is wrong without repeating the input, which may be long or harmful."""
    found = [{"where": ".".join(map(str, e["loc"])), "problem": e["msg"]} for e in error.errors()]
    return JSONResponse({"detail": found[:20]}, 422)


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
    return await request.body()  # Guard stops it at 5 MB


# The key check sits on the router, so a new route cannot be added without it.
api = APIRouter(prefix="/api/customers/{customer}", dependencies=[Depends(check_key)])


@api.post("/files")
def upload(
    customer: Customer, name: Text, person: Person, flow: Flow,
    content: Annotated[bytes, Depends(read_body)],
) -> dict:  # fmt: skip
    """Send the file itself as the request body."""
    return flow.upload(customer, name, content, person)


@api.get("/files")
def files(customer: Customer, flow: Flow) -> list[dict]:
    return flow.files(customer)


@api.get("/files/{file_id}")
def show(customer: Customer, file_id: FileId, flow: Flow) -> dict:
    return flow.show(customer, file_id)


@api.get("/files/{file_id}/events")
def events(customer: Customer, file_id: FileId, flow: Flow) -> list[dict]:
    """Who or what changed each value, from what, to what, and when."""
    return flow.events(customer, file_id)


@api.post("/files/{file_id}/suggest")
def suggest(customer: Customer, file_id: FileId, flow: Flow) -> dict:
    """Suggest a field for every column. With local AI this can take over a minute."""
    return flow.suggest(customer, file_id)


@api.post("/files/{file_id}/repair")
def repair(customer: Customer, file_id: FileId, flow: Flow) -> dict:
    """Let the repair agent propose more. Nothing counts until a person confirms it."""
    return flow.repair(customer, file_id)


@api.post("/files/{file_id}/confirm")
def confirm(customer: Customer, file_id: FileId, body: Confirm, person: Person, flow: Flow) -> dict:
    columns, words = body.model_dump()["columns"], body.model_dump()["words"]
    return flow.confirm(customer, file_id, body.revision, columns, words, person)


@api.post("/files/{file_id}/answers")
def answers(customer: Customer, file_id: FileId, body: Answers, person: Person, flow: Flow) -> dict:
    given = body.model_dump()["answers"]
    return flow.answer(customer, file_id, body.revision, given, person)


@api.post("/files/{file_id}/approve")
def approve(customer: Customer, file_id: FileId, body: Approve, person: Person, flow: Flow) -> dict:
    return flow.approve(customer, file_id, body.revision, body.invoices, person)


@api.get("/mappings")
def mappings(customer: Customer, flow: Flow) -> list[dict]:
    return flow.mappings(customer)


@api.post("/mappings/{version}/restore")
def restore(customer: Customer, version: Version, person: Person, flow: Flow) -> dict:
    return {"version": flow.restore(customer, version, person)}


@api.post("/invoices/{invoice_id}/retry")
def retry(customer: Customer, invoice_id: FileId, person: Person, flow: Flow) -> dict:
    flow.retry(customer, invoice_id, person)
    return {"status": "waiting for delivery"}


@api.get("/monitoring")
def monitoring(customer: Customer, flow: Flow) -> dict:
    return flow.monitoring(customer)


@api.post("/deliver")
def deliver(customer: Customer, flow: Flow) -> dict:
    """Send approved invoices to the MOCK network. No invoice leaves this computer."""
    return flow.deliver_due(customer)


app.include_router(api)
