import json
from datetime import date
from pathlib import Path

import pytest

from delta import search
from delta.ingest import DEFAULT_DATA_DIR, load
from delta.normalize import norm_name
from delta.search import Judgement, Query, Rerank, bm25, evidence_ok, profile_text, to_markdown, tokens

TODAY = date(2026, 12, 7)
FIXTURE = Path(__file__).parent / "fixtures" / "data"
ROOT = Path(__file__).resolve().parent.parent
CARLA, BEN = "linkedin.com/in/carla-diaz", "linkedin.com/in/ben-okoro"


@pytest.fixture
def net():
    return load(FIXTURE, today=TODAY)


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace Claude with canned answers keyed by schema."""
    answers = {}
    monkeypatch.setattr(search.llm, "ask", lambda system, prompt, schema, effort="medium": answers.get(schema))
    return answers


def test_tokens_drop_stopwords_and_accents():
    assert tokens("Someone at Zürich who could advise us on B2B") == ["zurich", "advise", "b2b"]


def test_bm25_prefers_the_matching_profile(net):
    scores = bm25(net, tokens("python postgres backend"))
    assert scores[BEN] > scores[CARLA] == 0


def test_profile_text_labels_experience_as_unverified(net):
    text = profile_text(net.people[CARLA])
    assert "Current role: VP Sales at Beta GmbH | DACH (source: profile headline)" in text
    assert "Unverified history: Intern at Other Corp" in text


def test_evidence_must_be_a_substring():
    text = "About: Built the DACH sales team from zero to 25."
    assert evidence_ok("built the DACH sales team  from zero to 25", text)
    assert not evidence_ok("scaled sales to 40 people", text)
    assert not evidence_ok("", text)


def test_without_claude_results_order_by_retrieval_score(net, fake_llm):
    results = search.search(net, "sales DACH team", TODAY)
    assert results[0].person.id == CARLA
    assert results[0].fit is None
    assert results[0].why.startswith("Matches: ")


def test_a_request_that_names_someone_returns_them_without_claude(net, fake_llm):
    results = search.search(net, "Who knows ben OKORO?", TODAY, searcher="dan")
    assert [r.person.id for r in results] == [BEN]
    assert (results[0].fit, results[0].why) == (3, "Named in your request.")
    assert results[0].route_lines[0].startswith("You know them directly: close")
    assert search.search(net, "Ben", TODAY, use_llm=False) == []  # a first name alone is not a name match


def test_location_flag_filters_hard_but_unknown_passes(net, fake_llm):
    results = search.search(net, "engineer sales fractional cfo", TODAY, location="Munich")
    ids = {r.person.id for r in results}
    assert BEN in ids  # Munich
    assert CARLA not in ids  # Berlin
    assert "google:gina-hart" in ids  # location unknown


def test_parsed_location_boosts_but_never_removes(net, fake_llm):
    fake_llm[Query] = Query(location="Munich", search_terms=["sales", "engineer"])
    results = search.search(net, "sales engineer", TODAY)
    assert {CARLA, BEN} <= {r.person.id for r in results}


def test_rerank_drops_low_fit_and_unsupported_quotes_then_orders_by_fit_and_route(net, fake_llm):
    fake_llm[Query] = Query(search_terms=["sales", "engineer", "cfo", "fractional"])
    candidates = search.search(net, "sales engineer cfo fractional", TODAY, use_llm=False)
    index = {r.person.id: i for i, r in enumerate(candidates)}
    fake_llm[Rerank] = Rerank(judgements=[
        Judgement(candidate=index[CARLA], fit=3, why="Built a DACH sales team.", evidence="from zero to 25"),
        Judgement(candidate=index[BEN], fit=3, why="Invented.", evidence="led a team of 500"),
        Judgement(candidate=index["google:gina-hart"], fit=1, why="Weak.", evidence="Fractional CFO"),
    ])
    results = search.search(net, "sales engineer cfo fractional", TODAY)
    assert [r.person.id for r in results] == [CARLA]
    assert results[0].evidence == "from zero to 25"


def test_rerank_ties_on_fit_break_on_route_tier(net, fake_llm):
    fake_llm[Query] = Query(search_terms=["sales", "engineer"])
    candidates = search.search(net, "sales engineer", TODAY, use_llm=False)
    index = {r.person.id: i for i, r in enumerate(candidates)}
    fake_llm[Rerank] = Rerank(judgements=[
        Judgement(candidate=index[CARLA], fit=2, why="Sales.", evidence="Sales"),
        Judgement(candidate=index[BEN], fit=2, why="Engineer.", evidence="Senior Backend Engineer"),
    ])
    results = search.search(net, "sales engineer", TODAY)
    assert [r.person.id for r in results] == [BEN, CARLA]  # Ben has a close route, Carla know well


def test_markdown_shows_route_and_uses_no_em_dash(net, fake_llm):
    results = search.search(net, "python postgres", TODAY, searcher="dan")
    md = to_markdown("python postgres", results)
    assert "**Ben Okoro**" in md
    assert "Best route: You know them directly: close" in md
    assert "—" not in md
    assert "No one in the pooled network" in to_markdown("x", [])


@pytest.mark.skipif(not DEFAULT_DATA_DIR.exists(), reason="challenge data not present")
def test_retrieval_recalls_every_expected_person_for_the_reranker(fake_llm):
    """The reranker can only promote who retrieval hands it: every expected person must be in the top 40."""
    real = load(today=TODAY)
    for case in json.loads((ROOT / "eval" / "golden.json").read_text(encoding="utf-8")):
        found = {norm_name(r.person.name) for r in search.search(real, case["request"], TODAY, limit=40)}
        missing = [n for n in case["expected"] if norm_name(n) not in found]
        assert missing == [], case["request"]
