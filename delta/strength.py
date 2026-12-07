"""Relationship strength: one tier per (member, person) edge, with the reason in words."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # ingest imports message_signals from here
    from .ingest import Edge, Network

CONNECTED, ACQUAINTED, KNOW_WELL, CLOSE = range(4)
TIER_NAMES = ["connected", "acquainted", "know well", "close"]

# Short keyword stems, matched against lowercased text. Unmatched text falls to the default tier.
NOTE_STEMS = {
    CLOSE: ("family", "godfather", "godmother", "close friend", "best friend", "trusted"),
    KNOW_WELL: ("neighbo", "football", "sport", "coffee", "tennis", "running", "gym"),
}
NOTE_DEFAULT = ACQUAINTED
WARM_STEMS = ("birthday", "dinner", "great seeing", "christmas", "owe you", "party")
PRACTICAL_STEMS = ("call tomorrow", "coffee", "deck", "quick question", "intro")

CLOSE_MIN_MESSAGES = 8
RECENT_DAYS = 365


@dataclass
class Route:
    member: str
    tier: int
    reason: str
    years: float  # since Connected On; 0 when unknown
    messages: int

    @property
    def tier_name(self) -> str:
        return TIER_NAMES[self.tier]


def _has(texts: list[str], stems: tuple[str, ...]) -> bool:
    return any(stem in text.lower() for text in texts for stem in stems)


def message_signals(text: str) -> tuple[bool, bool]:
    """(warm, practical) for one message. Ingest keeps these flags and drops the text."""
    return _has([text], WARM_STEMS), _has([text], PRACTICAL_STEMS)


def note_tier(note: str) -> int:
    if not note.strip():
        return CONNECTED
    for tier in (CLOSE, KNOW_WELL):
        if _has([note], NOTE_STEMS[tier]):
            return tier
    return NOTE_DEFAULT


def message_tier(edge: Edge, today: date) -> int:
    total = edge.sent + edge.received
    if total == 0:
        return CONNECTED
    two_way = edge.sent > 0 and edge.received > 0
    warm, practical = edge.warm, edge.practical
    recent = edge.last_message is not None and (today - edge.last_message).days <= RECENT_DAYS
    if two_way and warm and recent and total >= CLOSE_MIN_MESSAGES:
        return CLOSE
    if two_way and (warm or practical):
        return KNOW_WELL
    return ACQUAINTED


def route(edge: Edge, today: date) -> Route:
    tier = max(note_tier(edge.note), message_tier(edge, today))
    total = edge.sent + edge.received
    parts = []
    if edge.note.strip():
        parts.append("Google contact note")
    if total:
        direction = "two-way" if edge.sent and edge.received else "one-way"
        last = edge.last_message.strftime("%b %Y") if edge.last_message else "date unknown"
        parts.append(f"{total} message{'s' if total > 1 else ''}, {direction}, last {last}")
    if edge.connected_on:
        parts.append(f"connected since {edge.connected_on.year}")
    years = (today - edge.connected_on).days / 365.25 if edge.connected_on else 0.0
    return Route(edge.member, tier, "; ".join(parts), years, total)


def routes(net: Network, person_id: str, today: date) -> list[Route]:
    """Every member who knows the person, strongest first."""
    found = [route(edge, today) for edge in net.edges_for(person_id)]
    return sorted(found, key=lambda r: (r.tier, r.years, r.messages), reverse=True)


def for_searcher(found: list[Route], searcher: str | None) -> list[Route]:
    """Strongest first; on a tie the searcher's own link leads."""
    return sorted(found, key=lambda r: (-r.tier, r.member != searcher))


def describe(found: list[Route], net: Network, searcher: str | None = None) -> list[str]:
    """One line per route, strongest first: 'Tom: close (Google contact note; ...)'."""
    lines = []
    for r in for_searcher(found, searcher):
        who = "You know them directly" if r.member == searcher else net.members[r.member].name.split()[0]
        lines.append(f"{who}: {r.tier_name} ({r.reason})")
    return lines
