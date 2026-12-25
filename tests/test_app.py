import pytest
from fastapi.testclient import TestClient

from fde_invoice_onboarding.app import app, check_key, get_workflow
from fde_invoice_onboarding.workflow import Problem

BODY = {"revision": 1}


class FakeWorkflow:
    def __init__(self):
        self.calls = []

    def upload(self, customer, name, content, person):
        self.calls.append((customer, name, content, person))
        return {"id": 1, "already_uploaded": False}

    def approve(self, *given):
        raise Problem("This file changed in the meantime. Load it again.", 409)


@pytest.fixture
def client():
    app.dependency_overrides[get_workflow] = FakeWorkflow
    app.dependency_overrides[check_key] = lambda: "Asha"
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_page_and_health(client):
    assert "<h1>BijakVidhi</h1>" in client.get("/").text
    assert client.get("/health").json() == {"status": "ok"}


def test_upload_sends_the_file_as_the_body(client):
    url = "/api/customers/acme/files?name=a.csv"
    assert client.post(url, content=b"A,B\n1,2\n").json()["id"] == 1


def test_large_upload_is_stopped(client):
    url = "/api/customers/acme/files?name=a.csv"
    reply = client.post(url, content=b"x" * 5_000_001)
    assert (reply.status_code, reply.json()["detail"]) == (413, "The limit is 5 MB.")


def test_problem_becomes_a_clear_answer(client):
    url = "/api/customers/acme/files/1/approve"
    reply = client.post(url, json=BODY | {"invoices": ["1"]})
    assert (reply.status_code, "Load it again" in reply.json()["detail"]) == (409, True)


def test_strange_customer_name_is_refused(client):
    app.dependency_overrides.pop(check_key)
    assert client.get("/api/customers/Acme%20Ltd/files").status_code == 422
