from datetime import date
from pathlib import Path

import pytest

from delta.ingest import Person, apply_optout, company_from_headline, dedupe_connections, load, read_connections, resolve_role

FIXTURE = Path(__file__).parent / "fixtures" / "data"
TODAY = date(2026, 12, 7)
CARLA = "linkedin.com/in/carla-diaz"
BEN = "linkedin.com/in/ben-okoro"
ED = "linkedin.com/in/ed-vos,-van-1"


@pytest.fixture(scope="module")
def net():
    return load(FIXTURE, today=TODAY)


def test_notes_lines_are_skipped():
    rows = read_connections(FIXTURE / "anna_berg_linkedin_export" / "Connections.csv")
    assert rows[0]["First Name"] == "Carla"
    assert len(rows) == 5


def test_duplicates_collapse_to_earliest_and_deleted_rows_drop():
    rows = read_connections(FIXTURE / "anna_berg_linkedin_export" / "Connections.csv")
    kept = dedupe_connections(rows)
    assert len(kept) == 3
    carla = next(r for r in kept if "carla" in r["URL"])
    assert carla["Connected On"] == "01 Jan 2018"


def test_members_come_from_profiles_and_messages(net):
    assert set(net.members) == {"anna", "dan"}
    assert net.members["anna"].url == "linkedin.com/in/anna-berg"
    assert net.members["anna"].name == "Anna Berg"


def test_people_merge_across_exports_on_url(net):
    linkedin = [p for p in net.people.values() if not p.id.startswith("google:")]
    assert {p.id for p in linkedin} == {CARLA, BEN, ED}
    assert net.edges[("anna", CARLA)].connected_on == date(2018, 1, 1)
    assert net.edges[("dan", CARLA)].connected_on == date(2022, 12, 12)


def test_messages_count_both_directions_and_comma_urls(net):
    anna_carla = net.edges[("anna", CARLA)]
    assert (anna_carla.sent, anna_carla.received) == (2, 1)
    assert anna_carla.last_message == date(2026, 10, 2)
    assert net.edges[("anna", ED)].sent == 1
    assert net.edges[("anna", BEN)].sent == 1  # group message counts for every recipient


def test_google_contact_matches_by_email_from_a_duplicate_row(net):
    assert net.edges[("dan", CARLA)].note == "Neighbour"


def test_google_contact_matches_by_unique_name(net):
    assert net.edges[("dan", BEN)].note == "Close friend"


def test_unmatched_google_contact_becomes_a_person(net):
    gina = net.people["google:gina-hart"]
    assert gina.name == "Gina Hart"
    assert gina.role == "Fractional CFO at Hart Finance"
    assert net.edges[("dan", gina.id)].note == "Intro via Anna"


def test_enrichment_attaches_by_url_and_ignores_strangers(net):
    assert net.people[CARLA].name == "Carla Díaz"
    assert net.people[CARLA].skills == ["Sales", "B2B SaaS"]
    assert "linkedin.com/in/not-in-pool" not in net.people


def test_future_fetched_at_is_unknown_but_content_is_used(net):
    ben = net.people[BEN]
    assert ben.fetched_at is None
    assert ben.headline == "Senior Backend Engineer"
    assert net.people[CARLA].fetched_at == date(2026, 11, 20)


def test_headline_beats_contradicting_experience(net):
    carla = net.people[CARLA]
    assert carla.role == "VP Sales at Beta GmbH | DACH"
    assert carla.company == "Beta GmbH"
    assert carla.role_source == "profile headline"


def test_headline_without_company_borrows_connection_company(net):
    ben = net.people[BEN]
    assert ben.role == "Senior Backend Engineer"
    assert ben.company == "Old Co"


def test_role_falls_back_to_most_common_connection_role():
    p = Person(id="x", name="X", connection_roles=[("Acme", "CFO"), ("Acme", "CFO"), ("Old", "Analyst")])
    resolve_role(p)
    assert (p.role, p.company, p.role_source) == ("CFO at Acme", "Acme", "connection record")


def test_company_from_headline():
    assert company_from_headline("Founder & CEO at Taxfix 🚀") == "Taxfix"
    assert company_from_headline("CEO @ Quillbase | Business Angel | Berlin") == "Quillbase"
    assert company_from_headline("Founder, Brightloop (battery recycling)") == ""


def test_message_text_is_reduced_to_signals(net):
    edges = list(net.edges.values())
    assert not any(hasattr(e, "texts") for e in edges)
    assert any(e.warm or e.practical for e in edges)


def test_optout_removes_people_and_their_relationships():
    net = load(FIXTURE, today=TODAY)
    ids = {"linkedin.com/in/ben-okoro", "linkedin.com/in/carla-diaz"}
    assert ids <= net.people.keys()
    entries = ["https://www.linkedin.com/in/Ben-Okoro/", "Carla.Díaz@Example.com"]  # URL and email forms
    assert apply_optout(net, entries) == 2
    assert not ids & net.people.keys()
    assert all(pid in net.people for _, pid in net.edges)
