from datetime import date
from pathlib import Path

import pytest

from delta.ingest import DEFAULT_DATA_DIR, Edge, load
from delta.strength import (
    ACQUAINTED,
    CLOSE,
    CONNECTED,
    KNOW_WELL,
    describe,
    for_searcher,
    message_tier,
    note_tier,
    route,
    routes,
)

TODAY = date(2026, 12, 7)
FIXTURE = Path(__file__).parent / "fixtures" / "data"


def edge(texts: list[str] | None = None, **kw) -> Edge:
    e = Edge(member=kw.pop("member", "anna"), person_id=kw.pop("person_id", "p"), **kw)
    for text in texts or []:
        e.add_message_text(text)
    return e


WARM = ["Happy birthday!!", "Great seeing you last week, let's do dinner again soon"]


def test_connection_only_is_connected():
    assert route(edge(connected_on=date(2020, 1, 1)), TODAY).tier == CONNECTED


def test_notes_beat_connection_only():
    assert note_tier("Godfather of my son") == CLOSE
    assert note_tier("Close friend, family dinners") == CLOSE
    assert note_tier("Neighbour") == KNOW_WELL
    assert note_tier("Football Sundays") == KNOW_WELL
    assert note_tier("Met at a conference") == ACQUAINTED
    assert note_tier("Some unknown remark") == ACQUAINTED
    assert note_tier("") == CONNECTED


def test_two_way_beats_one_way():
    one_way = edge(sent=10, texts=WARM * 5, last_message=date(2026, 11, 1))
    two_way = edge(sent=2, received=2, texts=WARM * 2, last_message=date(2026, 11, 1))
    assert message_tier(one_way, TODAY) == ACQUAINTED
    assert message_tier(two_way, TODAY) == KNOW_WELL


def test_close_needs_volume_warmth_and_recency():
    close = edge(sent=5, received=4, texts=WARM * 5, last_message=date(2026, 6, 1))
    assert message_tier(close, TODAY) == CLOSE
    stale = edge(sent=5, received=4, texts=WARM * 5, last_message=date(2024, 6, 1))
    assert message_tier(stale, TODAY) == KNOW_WELL
    few = edge(sent=2, received=2, texts=WARM * 2, last_message=date(2026, 6, 1))
    assert message_tier(few, TODAY) == KNOW_WELL
    cold = edge(sent=5, received=4, texts=["Quick question about hiring"] * 9, last_message=date(2026, 6, 1))
    assert message_tier(cold, TODAY) == KNOW_WELL


def test_polite_texts_only_stay_acquainted():
    polite = edge(sent=1, received=1, texts=["Thanks for connecting!", "Hi, great to e-meet you"])
    assert message_tier(polite, TODAY) == ACQUAINTED


def test_highest_signal_wins_and_reason_lists_signals():
    r = route(edge(note="Neighbour", sent=1, texts=["Thanks for connecting!"], last_message=date(2026, 11, 3),
                   connected_on=date(2017, 5, 1)), TODAY)
    assert r.tier == KNOW_WELL
    assert r.reason == "Google contact note; 1 message, one-way, last Nov 2026; connected since 2017"


def test_routes_sort_by_tier_then_years_then_messages():
    net = load(FIXTURE, today=TODAY)
    carla = routes(net, "linkedin.com/in/carla-diaz", TODAY)
    # Dan has a "Neighbour" note (know well); Anna has 3 two-way messages incl. warm ones (know well).
    # Same tier, so the longer connection (Anna, 2018) leads.
    assert [r.member for r in carla] == ["anna", "dan"]
    assert [r.tier for r in carla] == [KNOW_WELL, KNOW_WELL]


def test_describe_puts_the_strongest_first_and_names_the_searcher():
    net = load(FIXTURE, today=TODAY)
    found = routes(net, "linkedin.com/in/ben-okoro", TODAY)
    assert describe(found, net)[0].startswith("Dan: close (Google contact note;")
    lines = describe(found, net, searcher="anna")
    assert lines[0].startswith("Dan: close")
    assert lines[1].startswith("You know them directly: acquainted (")


def test_the_searcher_leads_only_on_a_tie():
    net = load(FIXTURE, today=TODAY)
    carla = routes(net, "linkedin.com/in/carla-diaz", TODAY)  # Anna and Dan both know well
    assert [r.member for r in for_searcher(carla, "dan")] == ["dan", "anna"]


@pytest.mark.skipif(not DEFAULT_DATA_DIR.exists(), reason="challenge data not present")
def test_real_data_every_person_has_a_route_and_notes_map_as_designed():
    net = load(today=TODAY)
    assert all(routes(net, pid, TODAY) for pid in net.people)
    for e in net.edges.values():
        if "godfather" in e.note.lower():
            assert route(e, TODAY).tier == CLOSE
