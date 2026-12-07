"""Store the network in Postgres and read it back.

Ingest rebuilds the tables from the files on every run; search reads the whole network into memory.
"""

from __future__ import annotations

import os

import psycopg
from psycopg.types.json import Jsonb

from .ingest import Edge, Member, Network, Person

DEFAULT_DSN = "postgresql:///delta"

SCHEMA = """
DROP TABLE IF EXISTS edge, person, member;
CREATE TABLE member (
    key text PRIMARY KEY,
    name text NOT NULL,
    url text NOT NULL
);
CREATE TABLE person (
    id text PRIMARY KEY,
    name text NOT NULL,
    url text NOT NULL,
    headline text NOT NULL,
    about text NOT NULL,
    location text NOT NULL,
    skills text[] NOT NULL,
    experience jsonb NOT NULL,
    fetched_at date,
    connection_roles jsonb NOT NULL,
    emails text[] NOT NULL,
    role text NOT NULL,
    company text NOT NULL,
    role_source text NOT NULL
);
CREATE TABLE edge (
    member text NOT NULL REFERENCES member (key),
    person_id text NOT NULL REFERENCES person (id),
    connected_on date,
    note text NOT NULL,
    sent int NOT NULL,
    received int NOT NULL,
    last_message date,
    texts text[] NOT NULL,
    PRIMARY KEY (member, person_id)
);
"""


def dsn() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DSN)


def save(net: Network, conninfo: str | None = None) -> None:
    with psycopg.connect(conninfo or dsn()) as conn, conn.cursor() as cur:
        cur.execute(SCHEMA)
        cur.executemany(
            "INSERT INTO member VALUES (%s, %s, %s)",
            [(m.key, m.name, m.url) for m in net.members.values()],
        )
        cur.executemany(
            "INSERT INTO person VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (p.id, p.name, p.url, p.headline, p.about, p.location, p.skills, Jsonb(p.experience),
                 p.fetched_at, Jsonb(p.connection_roles), sorted(p.emails), p.role, p.company, p.role_source)
                for p in net.people.values()
            ],
        )
        cur.executemany(
            "INSERT INTO edge VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (e.member, e.person_id, e.connected_on, e.note, e.sent, e.received, e.last_message, e.texts)
                for e in net.edges.values()
            ],
        )


def load_network(conninfo: str | None = None) -> Network:
    net = Network()
    with psycopg.connect(conninfo or dsn()) as conn, conn.cursor() as cur:
        for key, name, url in cur.execute("SELECT key, name, url FROM member ORDER BY key"):
            net.members[key] = Member(key, name, url)
        for row in cur.execute("SELECT * FROM person ORDER BY id"):
            (pid, name, url, headline, about, location, skills, experience, fetched_at,
             roles, emails, role, company, role_source) = row
            net.people[pid] = Person(
                id=pid, name=name, url=url, headline=headline, about=about, location=location,
                skills=list(skills), experience=experience, fetched_at=fetched_at,
                connection_roles=[tuple(r) for r in roles], emails=set(emails),
                role=role, company=company, role_source=role_source,
            )
        for row in cur.execute("SELECT * FROM edge ORDER BY member, person_id"):
            member, person_id, connected_on, note, sent, received, last_message, texts = row
            net.edges[(member, person_id)] = Edge(
                member, person_id, connected_on, note, sent, received, last_message, list(texts)
            )
    return net
