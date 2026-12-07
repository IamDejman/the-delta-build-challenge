"""Load the LinkedIn exports, Google contacts and enrichment into one in-memory network."""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .normalize import clean_name, norm_email, norm_name, norm_url
from .strength import message_signals

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "delta_build_challenge_data"
DEFAULT_OPTOUT = Path(__file__).resolve().parent.parent / "optout.txt"

# A recipient URL can contain a comma ("...-francië,-van-46"), so split only before a new URL.
RECIPIENT_SPLIT = re.compile(r",\s*(?=https?://)")
HEADLINE_COMPANY = re.compile(r"(?:\bat\b|@)\s*([^|,·•(]+)", re.IGNORECASE)


@dataclass
class Member:
    key: str  # first name in lowercase, used by --as
    name: str
    url: str  # normalised profile URL


@dataclass
class Person:
    id: str  # normalised LinkedIn URL, or "google:<name>" for contacts not on LinkedIn
    name: str
    url: str = ""
    headline: str = ""
    about: str = ""
    location: str = ""
    skills: list[str] = field(default_factory=list)
    experience: list[dict] = field(default_factory=list)
    fetched_at: date | None = None  # None when missing or later than today
    connection_roles: list[tuple[str, str]] = field(default_factory=list)  # (company, position)
    emails: set[str] = field(default_factory=set)  # match keys only
    role: str = ""
    company: str = ""
    role_source: str = ""


@dataclass
class Edge:
    member: str
    person_id: str
    connected_on: date | None = None
    note: str = ""  # Google contact note
    sent: int = 0  # messages from the member to the person
    received: int = 0
    last_message: date | None = None
    warm: bool = False  # any message with a warm signal (birthday, dinner, ...)
    practical: bool = False  # any message with a practical signal (call, deck, intro, ...)

    def add_message_text(self, text: str) -> None:
        """Keep only the strength signals; the message text itself is never stored."""
        warm, practical = message_signals(text)
        self.warm = self.warm or warm
        self.practical = self.practical or practical


@dataclass
class Network:
    members: dict[str, Member] = field(default_factory=dict)
    people: dict[str, Person] = field(default_factory=dict)
    edges: dict[tuple[str, str], Edge] = field(default_factory=dict)

    def edges_for(self, person_id: str) -> list[Edge]:
        return [e for (_, pid), e in self.edges.items() if pid == person_id]

    def edge(self, member: str, person_id: str) -> Edge:
        return self.edges.setdefault((member, person_id), Edge(member, person_id))


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_connections(path: Path) -> list[dict[str, str]]:
    """Connections.csv starts with notes lines; the table begins at the 'First Name,' header."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("First Name,"))
    return list(csv.DictReader(lines[start:]))


def parse_date(text: str, fmt: str) -> date | None:
    try:
        return datetime.strptime(text.strip(), fmt).date()
    except ValueError:
        return None


def dedupe_connections(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Drop deleted accounts (no URL); keep the earliest 'Connected On' per URL."""
    kept: dict[str, dict[str, str]] = {}
    for row in rows:
        url = norm_url(row["URL"])
        if not url:
            continue
        when = parse_date(row["Connected On"], "%d %b %Y") or date.max
        old = kept.get(url)
        if old is None or when < (parse_date(old["Connected On"], "%d %b %Y") or date.max):
            kept[url] = row
    return list(kept.values())


def company_from_headline(headline: str) -> str:
    match = HEADLINE_COMPANY.search(headline)
    if not match:
        return ""
    return "".join(ch for ch in match.group(1) if ch.isalnum() or ch in " &-.'").strip()


def resolve_role(person: Person) -> None:
    """Headline first, then the most common Connections role. Experience never sets the role."""
    counts = Counter(r for r in person.connection_roles if any(r))
    company, position = counts.most_common(1)[0][0] if counts else ("", "")
    if person.headline:
        person.role = person.headline
        person.company = company_from_headline(person.headline) or company
        person.role_source = "profile headline"
    elif company or position:
        person.role = " at ".join(x for x in (position, company) if x)
        person.company = company
        person.role_source = "connection record"


def _member_url(messages: list[dict[str, str]]) -> str:
    """The export owner is the one URL that takes part in every message."""
    counts: Counter[str] = Counter()
    for m in messages:
        counts[norm_url(m["SENDER PROFILE URL"])] += 1
        for url in RECIPIENT_SPLIT.split(m["RECIPIENT PROFILE URLS"]):
            counts[norm_url(url)] += 1
    return counts.most_common(1)[0][0] if counts else ""


def _load_export(net: Network, export: Path) -> tuple[Member, list[dict[str, str]]]:
    profile = read_csv(export / "Profile.csv")[0]
    messages_path = export / "messages.csv"
    messages = read_csv(messages_path) if messages_path.exists() else []
    member = Member(
        key=profile["First Name"].strip().lower(),
        name=clean_name(profile["First Name"], profile["Last Name"]),
        url=_member_url(messages),
    )
    net.members[member.key] = member
    rows = read_connections(export / "Connections.csv")
    for row in dedupe_connections(rows):
        pid = norm_url(row["URL"])
        person = net.people.setdefault(
            pid, Person(id=pid, name=clean_name(row["First Name"], row["Last Name"]), url=row["URL"].strip())
        )
        person.connection_roles.append((row["Company"].strip(), row["Position"].strip()))
        net.edge(member.key, pid).connected_on = parse_date(row["Connected On"], "%d %b %Y")
    for row in rows:  # keep emails from duplicate rows too
        if norm_url(row["URL"]) and row["Email Address"].strip():
            net.people[norm_url(row["URL"])].emails.add(norm_email(row["Email Address"]))
    return member, messages


def _add_messages(net: Network, member: Member, messages: list[dict[str, str]]) -> None:
    for m in messages:
        sender = norm_url(m["SENDER PROFILE URL"])
        recipients = [norm_url(u) for u in RECIPIENT_SPLIT.split(m["RECIPIENT PROFILE URLS"]) if u.strip()]
        if sender == member.url:
            others, sent = recipients, True
        elif member.url in recipients:
            others, sent = [sender], False
        else:
            continue
        when = parse_date(m["DATE"][:10], "%Y-%m-%d")
        for other in others:
            if other not in net.people:
                continue
            edge = net.edge(member.key, other)
            if sent:
                edge.sent += 1
            else:
                edge.received += 1
            edge.add_message_text(m["CONTENT"])
            if when and (edge.last_message is None or when > edge.last_message):
                edge.last_message = when


def _add_enrichment(net: Network, path: Path, today: date) -> None:
    with open(path, encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    for rec in records:
        person = net.people.get(norm_url(rec.get("profile_url")))
        if person is None:
            continue
        if rec.get("full_name"):
            person.name = clean_name(rec["full_name"])
        person.headline = rec.get("headline") or ""
        person.about = rec.get("about") or ""
        person.location = rec.get("location") or ""
        person.skills = rec.get("skills") or []
        person.experience = rec.get("experience") or []
        fetched = parse_date((rec.get("fetched_at") or "")[:10], "%Y-%m-%d")
        person.fetched_at = fetched if fetched and fetched <= today else None


def _add_google_contacts(net: Network, member: Member, path: Path) -> None:
    """Match by email, else by a name that is unique in the pool; otherwise add a new person."""
    by_email = {e: p.id for p in net.people.values() for e in p.emails}
    name_counts = Counter(norm_name(p.name) for p in net.people.values())
    by_name = {norm_name(p.name): p.id for p in net.people.values() if name_counts[norm_name(p.name)] == 1}
    for row in read_csv(path):
        name = clean_name(row["First Name"], row["Last Name"])
        email = norm_email(row["E-mail 1 - Value"])
        pid = (by_email.get(email) if email else None) or by_name.get(norm_name(name))
        if pid is None:
            pid = "google:" + norm_name(name).replace(" ", "-")
            person = net.people.setdefault(pid, Person(id=pid, name=name))
            person.connection_roles.append((row["Organization Name"].strip(), row["Organization Title"].strip()))
            if email:
                person.emails.add(email)
        net.edge(member.key, pid).note = row["Notes"].strip()


def read_optout(path: Path | str) -> list[str]:
    """One LinkedIn URL or email per line; blank lines and # comments are skipped."""
    path = Path(path)
    if not path.exists():
        return []
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def apply_optout(net: Network, entries: list[str]) -> int:
    """Remove everyone who asked to be left out, with all their relationships. Returns how many."""
    emails = {norm_email(e) for e in entries if "@" in e and "/" not in e}
    urls = {norm_url(e) for e in entries if "/" in e}
    gone = {
        pid for pid, p in net.people.items()
        if (p.url and norm_url(p.url) in urls) or (p.emails & emails)
    }
    for pid in gone:
        del net.people[pid]
    net.edges = {key: e for key, e in net.edges.items() if key[1] not in gone}
    return len(gone)


def load(data_dir: Path | str = DEFAULT_DATA_DIR, today: date | None = None) -> Network:
    data_dir = Path(data_dir)
    today = today or date.today()
    net = Network()
    folders = sorted(data_dir.glob("*_linkedin_export"))
    exports = [_load_export(net, folder) for folder in folders]
    for member, messages in exports:
        _add_messages(net, member, messages)
    enrichment = data_dir / "enrichment" / "public_profiles.jsonl"
    if enrichment.exists():
        _add_enrichment(net, enrichment, today)
    for folder, (member, _) in zip(folders, exports):
        if (folder / "google_contacts.csv").exists():
            _add_google_contacts(net, member, folder / "google_contacts.csv")
    for person in net.people.values():
        resolve_role(person)
    return net
