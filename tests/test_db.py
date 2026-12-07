"""Postgres round trip. Uses TEST_DATABASE_URL (default the local `delta_test` database); skips if absent."""

import os
from datetime import date
from pathlib import Path

import psycopg
import pytest

from delta import db
from delta.ingest import load

TEST_DSN = os.environ.get("TEST_DATABASE_URL", "postgresql:///delta_test")
FIXTURE = Path(__file__).parent / "fixtures" / "data"


def _reachable() -> bool:
    try:
        psycopg.connect(TEST_DSN, connect_timeout=2).close()
        return True
    except psycopg.OperationalError:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason="test Postgres not reachable")


def test_round_trip_keeps_every_field():
    net = load(FIXTURE, today=date(2026, 12, 7))
    db.save(net, TEST_DSN)
    back = db.load_network(TEST_DSN)
    assert back.members == net.members
    assert back.people == net.people
    assert back.edges == net.edges


def test_save_replaces_previous_data():
    net = load(FIXTURE, today=date(2026, 12, 7))
    db.save(net, TEST_DSN)
    db.save(net, TEST_DSN)
    assert len(db.load_network(TEST_DSN).people) == len(net.people)
