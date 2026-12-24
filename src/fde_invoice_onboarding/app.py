import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .store import PostgresStore

app = FastAPI(title="fde-invoice-onboarding")
PAGE = Path(__file__).parent / "static/index.html"


class RequestIn(BaseModel):
    customer: str = Field(min_length=1, max_length=200)
    details: str = Field(min_length=1, max_length=5000)


@lru_cache
def get_store() -> PostgresStore:
    store = PostgresStore(os.environ["DATABASE_URL"])
    store.create_tables()
    return store


Store = Annotated[PostgresStore, Depends(get_store)]


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(PAGE)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/requests")
def list_requests(store: Store) -> list[dict]:
    return store.recent()


@app.post("/api/requests", status_code=201)
def add_request(body: RequestIn, store: Store) -> dict:
    return store.add(body.customer, body.details)
