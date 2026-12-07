"""Draft the note that asks for an introduction. The member edits and sends it; nothing is sent here."""

from __future__ import annotations

from pydantic import BaseModel, Field

from . import llm
from .strength import KNOW_WELL, TIER_NAMES

# Claude sees the request, the profile quote and the tie, never a name: [TO] and [PERSON] are filled in here.
SYSTEM = (
    "You draft a short message that a member of a small private group will edit and send themselves. "
    "Use only the request, the profile quote and the tie you are given. Do not invent facts, shared "
    "history or anything else about anyone. Ties run from weakest to strongest: connected (linked on "
    "LinkedIn, little contact), acquainted, know well, close. Let the tie set the tone without naming it, "
    "and with a weak tie make it easy to say no. Write [TO] for the recipient's first name and [PERSON] for the name of "
    "the person to be introduced. Never guess anyone's pronouns: use their name or 'they'. Put 'Hi [TO],' "
    "on its own line, then one or two short paragraphs, under 90 words in all, then a short thanks on its "
    "own line and no signature. Use no dashes as punctuation."
)


class Draft(BaseModel):
    note: str = Field(description="The message, starting 'Hi [TO],'")


def draft(request: str, evidence: str, tier: int, person: str, member: str | None, sender: str | None) -> str:
    """A note from the sender to the member on the best route, or to the person when `member` is None
    (the sender knows them directly). Names are first names, except `person`, which is the full name."""
    direct = member is None
    out = llm.ask(SYSTEM, _prompt(request, evidence, TIER_NAMES[tier], direct), Draft, effort="low")
    note = out.note.strip() if out else _template(request, evidence, tier, direct)
    note = note.replace("[TO]", person.split()[0] if direct else member).replace("[PERSON]", person)
    return f"{note}\n{sender}" if sender else note


def _prompt(request: str, evidence: str, tier_name: str, direct: bool) -> str:
    if direct:
        lines = [f"Write to [TO], whom I know directly (tie: {tier_name}), about my request."]
        owner = "[TO]"
    else:
        lines = [f"Write to [TO], a member of my group, asking them to introduce me to [PERSON], whom [TO] "
                 f"knows (tie: {tier_name})."]
        owner = "[PERSON]"
    lines.append(f"My request: {request}")
    if evidence:
        lines.append(f'From {owner}\'s profile: "{evidence}"')
    return "\n".join(lines)


def _template(request: str, evidence: str, tier: int, direct: bool) -> str:
    """Used when Claude is unavailable."""
    quote = f' ("{evidence}")' if evidence else ""
    if direct:
        body = f"I thought of you{quote}. Would you have time for a short call?"
    else:
        ask = ("Would you be happy to introduce us?" if tier >= KNOW_WELL
               else "Do you know them well enough to introduce us? No worries if not.")
        body = f"[PERSON] looks like a good fit{quote}. {ask}"
    return f"Hi [TO],\n\nI'm looking for this: {request}\n\n{body}\n\nThanks!"
