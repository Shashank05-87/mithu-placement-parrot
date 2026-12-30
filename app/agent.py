"""One debrief: the conversation, and the cards the student has really described."""
import re
from dataclasses import dataclass, field

from . import llm
from .prompts import greeting, interviewer

MAX_STUDENT_TURNS = 12  # keeps one debrief short and inside the free API limit
TOPICS = {"DSA", "DBMS", "OS", "Networks", "OOP", "AI/ML", "Projects", "Aptitude", "Communication", "HR", "Other"}


@dataclass
class Debrief:
    name: str
    company: str = ""
    role: str = ""
    round: str = ""
    cards: list[dict] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)
    line: str = ""  # what Mithu is saying now, for the voice

    def __post_init__(self):
        self.line = greeting(self.name)
        self.history.append({"role": "assistant", "content": self.line})

    def notes(self) -> dict:
        return {"company": self.company, "role": self.role, "round": self.round, "cards": self.cards}


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", s.casefold()).split())


def _update_cards(d: Debrief, proposed, said: list[str]) -> None:
    """The model may add or edit cards, never delete, and only with the student's own words as evidence."""
    by_id = {c["id"]: c for c in d.cards}
    for p in proposed if isinstance(proposed, list) else []:
        if not isinstance(p, dict):
            continue
        question = str(p.get("question") or "").strip()
        evidence = _norm(str(p.get("evidence") or ""))
        if not question or len(evidence) < 3 or not any(evidence in line for line in said):
            continue
        topic = p.get("topic") if p.get("topic") in TOPICS else "Other"
        card = by_id.get(p.get("id"))
        if card:
            card.update(question=question, topic=topic)
        elif all(_norm(c["question"]) != _norm(question) for c in d.cards):
            d.cards.append({"id": len(d.cards) + 1, "question": question, "topic": topic})


def next_reply(d: Debrief, text: str) -> tuple[str, bool]:
    """Take what the student said, update the notes, and return the reply and whether we are finished."""
    turn = {"role": "user", "content": text}
    out = llm.chat_json(interviewer(d.name, d.notes()), d.history + [turn])
    reply = str(out.get("reply") or "").strip() or "Sorry, could you say that again?"
    d.line = reply
    d.history += [turn, {"role": "assistant", "content": reply}]  # only after the call worked

    for key in ("company", "role", "round"):
        value = str(out.get(key) or "").strip()
        if value:
            setattr(d, key, value)
    lines = [m["content"] for m in d.history if m["role"] == "user"]
    _update_cards(d, out.get("cards"), [_norm(line) for line in lines])
    return reply, out.get("done") is True or len(lines) >= MAX_STUDENT_TURNS
