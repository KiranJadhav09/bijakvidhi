import pytest
from fastapi.testclient import TestClient

from fde_invoice_onboarding.app import app, get_store


class MemoryStore:
    def __init__(self):
        self.rows = []

    def add(self, customer, details):
        row = {"id": len(self.rows) + 1, "customer": customer, "details": details}
        self.rows.append(row)
        return row

    def recent(self, limit=50):
        return self.rows[::-1][:limit]


@pytest.fixture
def client():
    store = MemoryStore()
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_page_loads(client):
    assert "<h1>Requests</h1>" in client.get("/").text


def test_saved_request_is_listed(client):
    body = {"customer": "Clinic A", "details": "Export to CSV"}
    assert client.post("/api/requests", json=body).status_code == 201
    assert client.get("/api/requests").json()[0]["customer"] == "Clinic A"


def test_empty_request_is_rejected(client):
    body = {"customer": "", "details": "x"}
    assert client.post("/api/requests", json=body).status_code == 422
