import pytest
from fastapi.testclient import TestClient

from fde_invoice_onboarding.app import app, get_workflow
from fde_invoice_onboarding.workflow import Problem

BODY = {"person": "Asha", "revision": 1}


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
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_page_and_health(client):
    assert "<h1>BijakVidhi</h1>" in client.get("/").text
    assert client.get("/health").json() == {"status": "ok"}


def test_upload_sends_the_file_as_the_body(client):
    url = "/api/customers/acme/files?name=a.csv&person=Asha"
    assert client.post(url, content=b"A,B\n1,2\n").json()["id"] == 1


def test_large_upload_is_stopped(client):
    url = "/api/customers/acme/files?name=a.csv&person=Asha"
    reply = client.post(url, content=b"x" * 5_000_001)
    assert (reply.status_code, reply.json()["detail"]) == (422, "The file is larger than 5 MB.")


def test_problem_becomes_a_clear_answer(client):
    url = "/api/customers/acme/files/1/approve"
    reply = client.post(url, json=BODY | {"invoices": ["1"]})
    assert (reply.status_code, "Load it again" in reply.json()["detail"]) == (409, True)


def test_approval_needs_a_person(client):
    url = "/api/customers/acme/files/1/approve"
    assert client.post(url, json={"revision": 1, "invoices": ["1"]}).status_code == 422
    assert client.post(url, json=BODY | {"person": "", "invoices": ["1"]}).status_code == 422


def test_strange_customer_name_is_refused(client):
    assert client.get("/api/customers/Acme%20Ltd/files").status_code == 422
