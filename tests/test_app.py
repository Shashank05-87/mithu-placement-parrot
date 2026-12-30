"""Runs without an API key: Groq is replaced by fixed answers."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import agent, llm
from app.main import app, sessions


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    return TestClient(app)


def fake_chat(monkeypatch, **out):
    monkeypatch.setattr(llm, "chat_json", lambda system, messages: out)


def card(question, evidence, id=0, topic="DSA"):
    return {"id": id, "question": question, "topic": topic, "evidence": evidence}


def begin(client):
    return client.post("/session", json={"name": " Asha "}).json()["id"]


AUDIO = {"audio": ("t.webm", b"x", "audio/webm")}


def test_drops_a_question_the_student_never_said(monkeypatch):
    d = agent.Debrief("Asha")
    fake_chat(monkeypatch, reply="ok", cards=[card("Reverse a linked list", "reverse a linked list"),
                                              card("Explain deadlock", "asked about deadlock")])
    agent.next_reply(d, "They asked me to REVERSE a linked-list.")
    assert [c["question"] for c in d.cards] == ["Reverse a linked list"]


def test_agent_words_are_not_evidence(monkeypatch):
    d = agent.Debrief("Asha")
    fake_chat(monkeypatch, reply="ok", cards=[card("Which round?", "which round")])
    agent.next_reply(d, "Acme, the first one")
    assert d.cards == []


def test_hindi_evidence_matches(monkeypatch):
    d = agent.Debrief("Asha")
    fake_chat(monkeypatch, reply="ठीक है", cards=[card("What is normalization?", "normalization क्या है", topic="DBMS")])
    agent.next_reply(d, "उन्होंने पूछा normalization क्या है?")
    assert len(d.cards) == 1


def test_detail_updates_the_same_card(monkeypatch):
    d = agent.Debrief("Asha")
    fake_chat(monkeypatch, reply="Which topic?", company="Acme", cards=[card("Write an essay", "an essay")])
    agent.next_reply(d, "We wrote an essay")
    fake_chat(monkeypatch, reply="Nice", company="", cards=[card("Write an essay on remote work", "remote work", id=1)])
    agent.next_reply(d, "It was on remote work")
    assert [c["question"] for c in d.cards] == ["Write an essay on remote work"]
    assert d.company == "Acme"  # an empty value does not erase what we know


def test_bad_model_output_does_not_crash(monkeypatch):
    d = agent.Debrief("Asha")
    fake_chat(monkeypatch, reply=None, company=None, cards=["x", {"question": None}, card("Q?", "hello", topic=["odd"][0])])
    agent.next_reply(d, "hello")
    assert d.cards[0]["topic"] == "Other"


def test_stops_at_the_turn_limit(monkeypatch):
    fake_chat(monkeypatch, reply="And then?", done=False)
    d = agent.Debrief("Asha")
    results = [agent.next_reply(d, "more")[1] for _ in range(agent.MAX_STUDENT_TURNS)]
    assert results[-1] is True and not any(results[:-1])


def test_failed_turn_can_be_retried(monkeypatch):
    def boom(*_):
        raise llm.LLMError("limit")
    monkeypatch.setattr(llm, "chat_json", boom)
    d = agent.Debrief("Asha")
    with pytest.raises(llm.LLMError):
        agent.next_reply(d, "Acme")
    assert len(d.history) == 1


def test_full_flow(client, monkeypatch):
    sid = begin(client)
    assert "Asha" in sessions[sid].line
    monkeypatch.setattr(llm, "transcribe", lambda *a: "Acme asked me to reverse a linked list")
    fake_chat(monkeypatch, reply="Anything else?", company="Acme", cards=[card("Reverse a linked list", "reverse a linked list")])
    r = client.post(f"/session/{sid}/turn", files=AUDIO).json()
    assert r["company"] == "Acme" and len(r["cards"]) == 1
    body = {"company": "Acme", "questions": [{"question": "Reverse a linked list", "topic": "DSA"}]}
    assert client.post(f"/session/{sid}/save", json=body).json() == {"saved": 1}
    assert client.post(f"/session/{sid}/save", json=body).status_code == 404  # no double save
    row = client.get("/companies/questions?name=acme").json()[0]
    assert row["question"] == "Reverse a linked list" and row["shared_by"] == ""  # name stays private by default


def test_name_is_shown_only_when_chosen(client):
    body = {"company": "Acme", "show_name": True, "questions": [{"question": "Reverse a list"}]}
    client.post(f"/session/{begin(client)}/save", json=body)
    assert client.get("/companies/questions?name=Acme").json()[0]["shared_by"] == "Asha"


def test_hindi_reply_uses_the_browser_voice(client, monkeypatch):
    sid = begin(client)
    monkeypatch.setattr(llm, "speak", lambda text: b"wav")
    assert client.get(f"/session/{sid}/voice").content == b"wav"
    sessions[sid].line = "कौन सा round था?"
    assert client.get(f"/session/{sid}/voice").status_code == 204


def test_old_database_still_works(client, tmp_path):
    con = sqlite3.connect(tmp_path / "t.db")
    con.execute("CREATE TABLE questions (id INTEGER PRIMARY KEY, company TEXT, role TEXT, round TEXT, topic TEXT, question TEXT, created_at TEXT)")
    con.execute("INSERT INTO questions (company, question) VALUES ('Old', 'Kept')")
    con.commit(); con.close()
    assert client.get("/companies/questions?name=old").json()[0]["question"] == "Kept"


def test_companies_group_names_and_count_repeats(client):
    def add(company, *questions):
        body = {"company": company, "round": "Technical 1", "questions": [{"question": q, "topic": "DSA"} for q in questions]}
        client.post(f"/session/{begin(client)}/save", json=body)
    add("Acme", "Reverse a list")
    add("ACME ", "reverse a list?", "Find a loop")
    assert client.get("/companies").json() == [{"company": "Acme", "questions": 2, "rounds": 1, "topics": {"DSA": 2}}]
    rows = client.get("/companies/questions?name=acme").json()
    assert [(q["question"], q["times"]) for q in rows] == [("Reverse a list", 2), ("Find a loop", 1)]
    assert client.get("/companies/questions?name=ac").json() == []


def test_every_page_opens(client):
    assert all(client.get(p).status_code == 200 for p in ("/", "/senior", "/junior"))


def test_silence_asks_again(client, monkeypatch):
    monkeypatch.setattr(llm, "transcribe", lambda *a: "")
    sid = begin(client)
    r = client.post(f"/session/{sid}/turn", files=AUDIO).json()
    assert r["heard"] == "" and "repeat" in r["reply"]
    assert sessions[sid].line == r["reply"]  # the voice must say the same thing as the screen


def test_missing_key_is_explained(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = client.post(f"/session/{begin(client)}/turn", files=AUDIO)
    assert r.status_code == 502 and "GROQ_API_KEY" in r.json()["detail"]


def test_blank_name_or_company_is_refused(client):
    assert client.post("/session", json={"name": "  "}).status_code == 422
    body = {"company": "  ", "questions": [{"question": "abc"}]}
    assert client.post(f"/session/{begin(client)}/save", json=body).status_code == 422
