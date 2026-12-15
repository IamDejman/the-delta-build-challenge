"""Search: parse the request, retrieve with BM25, rerank with Claude, order by fit then route."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, Field

from . import llm
from .ingest import Network, Person
from .normalize import norm_location, norm_name, strip_accents
from .strength import Route, describe, routes

RETRIEVE = 40
MIN_FIT = 2
STOPWORDS = set(
    "a an and are as at be by could for from has have i in is it me might my of on or our someone "
    "the to us we who with would people person".split()
)


class Query(BaseModel):
    role: str = Field("", description="Role or kind of person wanted, empty if none")
    seniority: str = Field("", description="Seniority wanted, empty if none")
    location: str = Field("", description="City, region or country wanted, empty if none")
    company: str = Field("", description="Company the person should work at, empty if none")
    time_window: str = Field("", description="Period as ISO dates 'YYYY-MM-DD to YYYY-MM-DD', empty if none")
    search_terms: list[str] = Field(description="Words and short phrases a matching profile would contain")


class Judgement(BaseModel):
    candidate: int
    fit: int = Field(description="0 not a match, 1 weak, 2 matches the core, 3 matches every part")
    why: str = Field(description="One short sentence for a non-technical reader")
    evidence: str = Field(description="Exact quote from the candidate's profile, under 20 words")


class Rerank(BaseModel):
    judgements: list[Judgement]


@dataclass
class Result:
    person: Person
    score: float
    fit: int | None = None  # None when Claude was not used
    why: str = ""
    evidence: str = ""
    routes: list[Route] = field(default_factory=list)
    route_lines: list[str] = field(default_factory=list)


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9+#]+", strip_accents(text.lower()))
    return [w for w in words if w not in STOPWORDS]


def profile_text(p: Person) -> str:
    """What retrieval indexes and what the reranker reads. Experience is labelled as unverified."""
    lines = [
        f"Current role: {p.role or 'unknown'} (source: {p.role_source or 'unknown'})",
        f"Location: {p.location or 'unknown'}",
    ]
    if p.about:
        lines.append(f"About: {p.about}")
    if p.skills:
        lines.append(f"Skills: {', '.join(p.skills)}")
    roles = sorted({" at ".join(x for x in (pos, co) if x) for co, pos in p.connection_roles if co or pos})
    if roles:
        lines.append(f"Connection records: {'; '.join(roles)}")
    history = []
    for x in p.experience:
        span = f"{x.get('start', '?')} to {x.get('end') or 'present'}"
        desc = f": {x['description']}" if x.get("description") else ""
        history.append(f"{x.get('title', '')} at {x.get('company') or 'unknown'} ({span}){desc}")
    if history:
        lines.append(f"Unverified history: {'; '.join(history)}")
    return "\n".join(lines)


def _indexed_text(p: Person) -> str:
    """BM25 covers headline, about, skills and Connections roles; not the noisy experience."""
    roles = " ".join(f"{pos} {co}" for co, pos in p.connection_roles)
    return " ".join([p.role, p.about, " ".join(p.skills), roles])


def bm25(net: Network, terms: list[str], k1: float = 1.5, b: float = 0.75) -> dict[str, float]:
    docs = {pid: Counter(tokens(_indexed_text(p))) for pid, p in net.people.items()}
    avg = sum(sum(d.values()) for d in docs.values()) / max(len(docs), 1)
    df = Counter(t for d in docs.values() for t in d)
    n = len(docs)
    scores = {}
    for pid, d in docs.items():
        length = sum(d.values())
        s = 0.0
        for t in set(terms):
            if t in d:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * d[t] * (k1 + 1) / (d[t] + k1 * (1 - b + b * length / avg))
        scores[pid] = s
    return scores


def _boost(p: Person, q: Query) -> float:
    """Preferences raise a score; they never remove anyone."""
    factor = 1.0
    if q.location and norm_location(q.location) == norm_location(p.location):
        factor *= 1.3
    if q.company and q.company.lower() in f"{p.company} {p.role}".lower():
        factor *= 1.5
    return factor


def named(net: Network, request: str) -> list[Person]:
    """People whose full name is in the request. Matched here: names are not indexed or sent to Claude."""
    words = set(norm_name(request).split())
    return [p for p in net.people.values() if len(n := norm_name(p.name).split()) > 1 and set(n) <= words]


def evidence_ok(quote: str, text: str) -> bool:
    squash = lambda s: " ".join(s.lower().split()).strip(" .\"'")  # noqa: E731
    return bool(squash(quote)) and squash(quote) in squash(text)


PARSE_SYSTEM = (
    "You turn a request for people from a pooled professional network into search preferences. "
    "Today is {today}. Fill only what the request states. For search_terms give 10 to 20 single words "
    "or short phrases a matching LinkedIn profile would contain, including synonyms and related terms "
    "(for 'data scientist': data science, machine learning, statistics, ML, Python)."
)

RERANK_SYSTEM = (
    "You judge how well people from a professional network fit a request. Today is {today}. "
    "Score each candidate: 3 matches every part of the request, 2 matches its core, 1 weak, 0 not a "
    "match. A stated time window is met when any part of the period described falls inside it. "
    "'Current role' is the most reliable line; 'Unverified history' comes from a scraped source and "
    "may be out of date, so do not let it override the current role. For evidence copy one short "
    "quote exactly as written in that candidate's profile. Write 'why' as one plain sentence without "
    "dashes used as punctuation. Return a judgement for every candidate."
)


def search(
    net: Network,
    request: str,
    today: date,
    searcher: str | None = None,
    location: str | None = None,
    limit: int = 10,
    use_llm: bool = True,
) -> list[Result]:
    hits = named(net, request)
    if hits:  # the request is about these people: no retrieval and no Claude call
        found = [Result(p, 0.0, fit=3, why="Named in your request.", routes=routes(net, p.id, today)) for p in hits]
        found.sort(key=lambda r: r.routes[0].tier if r.routes else -1, reverse=True)
        for r in found:
            r.route_lines = describe(r.routes, net, searcher)
        return found[:limit]
    query = llm.ask(PARSE_SYSTEM.format(today=today), request, Query, effort="low") if use_llm else None
    query = query or Query(search_terms=[])
    terms = tokens(request) + [t for phrase in query.search_terms for t in tokens(phrase)]
    raw = bm25(net, terms)
    people = net.people.values()
    if location:  # explicit flag: hard filter, unknown locations pass
        people = [p for p in people if not p.location or norm_location(p.location) == norm_location(location)]
    scored = sorted(
        (Result(p, raw[p.id] * _boost(p, query)) for p in people if raw[p.id] > 0),
        key=lambda r: r.score,
        reverse=True,
    )[:RETRIEVE]

    judged = _rerank(scored, request, query, today) if use_llm and scored else None
    if judged is not None:
        scored = judged
    for r in scored:
        r.routes = routes(net, r.person.id, today)
        r.route_lines = describe(r.routes, net, searcher)
        if r.fit is None:
            hits = sorted(set(terms) & set(tokens(_indexed_text(r.person))))
            r.why = "Matches: " + ", ".join(hits[:8])
    if judged is not None:  # fit first, then the best route; without Claude, relevance alone
        scored.sort(key=lambda r: (r.fit, r.routes[0].tier if r.routes else -1, r.score), reverse=True)
    return scored[:limit]


def _rerank(cands: list[Result], request: str, query: Query, today: date) -> list[Result] | None:
    texts = [profile_text(r.person) for r in cands]
    blocks = "\n\n".join(f"[{i}]\n{t}" for i, t in enumerate(texts))
    window = f"\nTime window: {query.time_window}" if query.time_window else ""
    prompt = f"Request: {request}{window}\n\nCandidates:\n\n{blocks}"
    out = llm.ask(RERANK_SYSTEM.format(today=today), prompt, Rerank)
    if out is None:
        return None
    kept = []
    for j in out.judgements:
        if not 0 <= j.candidate < len(cands) or j.fit < MIN_FIT:
            continue
        if not evidence_ok(j.evidence, texts[j.candidate]):
            continue  # an unsupported score is dropped
        r = cands[j.candidate]
        r.fit, r.why, r.evidence = j.fit, j.why, j.evidence
        kept.append(r)
    return kept


def to_markdown(request: str, results: list[Result]) -> str:
    lines = [f"## {request}", ""]
    if not results:
        return "\n".join(lines + ["No one in the pooled network fits this request.", ""])
    for i, r in enumerate(results, 1):
        p = r.person
        fit = f" · fit {r.fit}/3" if r.fit is not None else ""
        lines.append(f"{i}. **{p.name}**: {p.role or 'role unknown'} · {p.location or 'location unknown'}{fit}")
        lines.append(f"   - Why: {r.why}")
        if r.evidence:
            lines.append(f'   - Evidence: "{r.evidence}"')
        if r.route_lines:
            lines.append(f"   - Best route: {r.route_lines[0]}")
        for other in r.route_lines[1:]:
            lines.append(f"   - Also: {other}")
    return "\n".join(lines + [""])
