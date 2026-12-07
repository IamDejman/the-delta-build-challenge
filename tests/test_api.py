from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from delta import api, search
from delta.ingest import load

FIXTURE = Path(__file__).parent / "fixtures" / "data"


@pytest.fixture
def client(monkeypatch):
    net = load(FIXTURE, today=date(2026, 12, 7))
    monkeypatch.setattr(api, "network", lambda: net)
    monkeypatch.setattr(search.llm, "ask", lambda *a, **k: None)  # no network calls in tests
    return TestClient(api.app)


def test_members(client):
    assert client.get("/api/members").json() == [
        {"key": "anna", "name": "Anna Berg"},
        {"key": "dan", "name": "Dan Fox"},
    ]


def test_search_returns_people_with_routes(client):
    body = client.get("/api/search", params={"q": "python postgres", "as": "dan", "today": "2026-12-07"}).json()
    assert body["used_claude"] is False
    top = body["results"][0]
    assert top["name"] == "Ben Okoro"
    first, second = top["routes"]
    assert (first["member"], first["you"], first["tier_name"]) == ("dan", True, "close")
    assert (second["name"], second["you"], second["tier"]) == ("Anna", False, 1)


def test_search_rejects_unknown_member_and_short_queries(client):
    assert client.get("/api/search", params={"q": "python", "as": "zoe"}).status_code == 422
    assert client.get("/api/search", params={"q": "py"}).status_code == 422


def test_search_with_no_match_returns_an_empty_list(client):
    assert client.get("/api/search", params={"q": "astronaut"}).json()["results"] == []
