"""HTTP API for the web interface: `uvicorn delta.api:app`."""

from __future__ import annotations

from datetime import date
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from . import db, search
from .strength import for_searcher
from .ingest import Network

app = FastAPI(title="Pooled network search")


class MemberOut(BaseModel):
    key: str
    name: str


class RouteOut(BaseModel):
    member: str
    name: str  # first name of the group member
    you: bool  # the person searching knows them directly
    tier: int  # 0 connected, 1 acquainted, 2 know well, 3 close
    tier_name: str
    reason: str


class ResultOut(BaseModel):
    name: str
    role: str
    role_source: str
    location: str
    url: str
    fit: int | None
    why: str
    evidence: str
    routes: list[RouteOut]  # strongest first; on a tie the searcher's own link leads


class SearchOut(BaseModel):
    request: str
    used_claude: bool
    results: list[ResultOut]


@lru_cache(maxsize=1)
def network() -> Network:
    """Read once per process; restart the API after re-running ingest."""
    return db.load_network()


@app.get("/api/members")
def members() -> list[MemberOut]:
    return [MemberOut(key=m.key, name=m.name) for m in network().members.values()]


@app.get("/api/search")
def run_search(
    q: str = Query(min_length=3, max_length=500),
    searcher: str | None = Query(None, alias="as"),
    location: str | None = None,
    today: date | None = None,
) -> SearchOut:
    net = network()
    if searcher and searcher not in net.members:
        raise HTTPException(422, f"'as' must be one of: {', '.join(sorted(net.members))}")
    results = search.search(net, q, today or date.today(), searcher or None, location or None)
    return SearchOut(
        request=q,
        used_claude=any(r.fit is not None for r in results),
        results=[
            ResultOut(
                name=r.person.name,
                role=r.person.role,
                role_source=r.person.role_source,
                location=r.person.location,
                url=r.person.url,
                fit=r.fit,
                why=r.why,
                evidence=r.evidence,
                routes=[
                    RouteOut(
                        member=rt.member,
                        name=net.members[rt.member].name.split()[0],
                        you=rt.member == searcher,
                        tier=rt.tier,
                        tier_name=rt.tier_name,
                        reason=rt.reason,
                    )
                    for rt in for_searcher(r.routes, searcher)
                ],
            )
            for r in results
        ],
    )
