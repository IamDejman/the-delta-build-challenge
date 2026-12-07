from delta import intro
from delta.intro import Draft

REQUEST = "A fractional CFO for a seed startup"
EVIDENCE = "Ran 12 financing rounds"


def capture(monkeypatch, note):
    calls = []

    def fake_ask(system, prompt, schema, effort="medium"):
        calls.append(system + prompt)
        return schema(note=note) if note else None

    monkeypatch.setattr(intro.llm, "ask", fake_ask)
    return calls


def test_claude_sees_request_quote_and_tie_but_no_names(monkeypatch):
    calls = capture(monkeypatch, "Hi [TO],\n\nCould you introduce me to [PERSON]? Thanks!")
    note = intro.draft(REQUEST, EVIDENCE, 1, "Carla Diaz", member="Anna", sender="Dan")
    sent = calls[0]
    assert REQUEST in sent and EVIDENCE in sent and "tie: acquainted" in sent
    assert not any(name in sent for name in ("Carla", "Diaz", "Anna", "Dan"))
    assert note == "Hi Anna,\n\nCould you introduce me to Carla Diaz? Thanks!\nDan"


def test_direct_note_goes_to_the_person(monkeypatch):
    calls = capture(monkeypatch, "Hi [TO], quick question about CFO work. Thanks!")
    note = intro.draft(REQUEST, EVIDENCE, 3, "Carla Diaz", member=None, sender="Dan")
    assert "whom I know directly (tie: close)" in calls[0]
    assert note == "Hi Carla, quick question about CFO work. Thanks!\nDan"


def test_template_without_claude_softens_a_weak_ask(monkeypatch):
    capture(monkeypatch, None)
    weak = intro.draft(REQUEST, EVIDENCE, 0, "Carla Diaz", member="Anna", sender=None)
    assert weak.startswith("Hi Anna,") and f'Carla Diaz looks like a good fit ("{EVIDENCE}")' in weak
    assert "No worries if not." in weak and weak.endswith("Thanks!")
    strong = intro.draft(REQUEST, "", 3, "Carla Diaz", member="Anna", sender="Dan")
    assert "Would you be happy to introduce us?" in strong and "(" not in strong
    assert strong.endswith("Thanks!\nDan")


def test_draft_schema_is_one_note_field():
    assert list(Draft.model_json_schema()["properties"]) == ["note"]
