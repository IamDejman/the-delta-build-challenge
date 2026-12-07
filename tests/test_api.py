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


def test_routes_stay_strongest_first_when_the_searcher_is_weaker(client):
    body = client.get("/api/search", params={"q": "python postgres", "as": "anna", "today": "2026-12-07"}).json()
    first, second = body["results"][0]["routes"]
    assert (first["member"], first["you"], first["tier_name"]) == ("dan", False, "close")
    assert (second["member"], second["you"], second["tier_name"]) == ("anna", True, "acquainted")


def test_search_rejects_unknown_member_and_short_queries(client):
    assert client.get("/api/search", params={"q": "python", "as": "zoe"}).status_code == 422
    assert client.get("/api/search", params={"q": "py"}).status_code == 422


def test_search_with_no_match_returns_an_empty_list(client):
    assert client.get("/api/search", params={"q": "astronaut"}).json()["results"] == []


def intro_body(**overrides):
    body = {"request": "python postgres", "person": "Ben Okoro", "evidence": "", "member": "anna", "tier": 1,
            "searcher": "dan"}
    return {**body, **overrides}


def test_intro_drafts_a_note_to_the_member_on_the_route(client):
    note = client.post("/api/intro", json=intro_body()).json()["note"]
    assert note.startswith("Hi Anna,") and "Ben Okoro" in note and note.endswith("\nDan")


def test_intro_goes_to_the_person_when_the_searcher_knows_them(client):
    note = client.post("/api/intro", json=intro_body(member="dan", tier=3)).json()["note"]
    assert note.startswith("Hi Ben,") and note.endswith("\nDan")


def test_intro_rejects_unknown_members_and_bad_tiers(client):
    assert client.post("/api/intro", json=intro_body(member="zoe")).status_code == 422
    assert client.post("/api/intro", json=intro_body(searcher="zoe")).status_code == 422
    assert client.post("/api/intro", json=intro_body(tier=4)).status_code == 422
