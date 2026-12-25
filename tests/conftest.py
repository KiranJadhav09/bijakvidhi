"""Shared by the tests that use a real PostgreSQL database, each in its own temporary schema."""

import os
import uuid

import psycopg
import pytest

from fde_invoice_onboarding.checker import CheckerProcess
from fde_invoice_onboarding.generate import OUT
from fde_invoice_onboarding.knowledge import Knowledge
from fde_invoice_onboarding.llm import LanguageModel
from fde_invoice_onboarding.store import Store
from fde_invoice_onboarding.workflow import Workflow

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


@pytest.fixture(scope="session")
def parts():
    if not READY:
        pytest.skip("run `make db` and `make data` first")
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
