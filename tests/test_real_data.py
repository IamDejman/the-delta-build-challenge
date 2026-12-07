"""Sanity checks on the real challenge data. Skipped when the (gitignored) data folder is absent."""

from datetime import date

import pytest

from delta.ingest import DEFAULT_DATA_DIR, load

pytestmark = pytest.mark.skipif(not DEFAULT_DATA_DIR.exists(), reason="challenge data not present")


@pytest.fixture(scope="module")
def net():
    return load(today=date(2026, 12, 7))


def test_people_counts(net):
    google_only = [p for p in net.people.values() if p.id.startswith("google:")]
    assert len(net.people) - len(google_only) == 528
    assert len(google_only) == 15


def test_four_members_and_none_in_the_pool(net):
    assert len(net.members) == 4
    assert all(m.url and m.url not in net.people for m in net.members.values())


def test_every_edge_points_to_a_person_and_a_member(net):
    for (member, person_id), edge in net.edges.items():
        assert member in net.members
        assert person_id in net.people
        assert (edge.member, edge.person_id) == (member, person_id)


def test_connection_and_message_totals(net):
    edges = net.edges.values()
    assert sum(1 for e in edges if e.connected_on) == 968 - 4 - 4  # minus deleted and duplicate rows
    assert sum(e.sent + e.received for e in edges) == 1088
    assert sum(1 for e in edges if e.sent or e.received) == 314


def test_every_person_has_a_role_or_is_google_only(net):
    missing = [p for p in net.people.values() if not p.role and not p.id.startswith("google:")]
    assert missing == []
