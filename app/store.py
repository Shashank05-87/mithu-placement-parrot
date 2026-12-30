"""SQLite storage. One row per question, so juniors can search by company."""
import os
import sqlite3
from contextlib import closing


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(os.getenv("DB_PATH", "debriefs.db"))
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY, company TEXT NOT NULL, role TEXT, round TEXT,
        topic TEXT, question TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, shared_by TEXT DEFAULT '')""")
    if "shared_by" not in [c["name"] for c in con.execute("PRAGMA table_info(questions)")]:
        con.execute("ALTER TABLE questions ADD COLUMN shared_by TEXT DEFAULT ''")  # databases from version 1
    return con


def save(company: str, role: str, round_: str, shared_by: str, questions: list[dict]) -> int:
    rows = [(company.strip(), role.strip(), round_.strip(), shared_by, q["topic"], q["question"].strip())
            for q in questions]
    with closing(_connect()) as con, con:
        con.executemany("INSERT INTO questions (company, role, round, shared_by, topic, question) "
                        "VALUES (?,?,?,?,?,?)", rows)
    return len(rows)


def _merged() -> list[dict]:
    """All questions. The same question asked in the same company and round is counted, not repeated."""
    merged: dict[tuple, dict] = {}
    with closing(_connect()) as con:
        for r in con.execute("SELECT * FROM questions ORDER BY id"):
            q = {k: r[k] or "" for k in ("company", "role", "round", "topic", "question", "shared_by")}
            q["topic"] = q["topic"] or "Other"
            key = (q["company"].casefold(), q["round"].casefold(), q["question"].casefold().strip(" .?!"))
            merged.setdefault(key, {**q, "times": 0})["times"] += 1
    return sorted(merged.values(), key=lambda q: -q["times"])


def companies() -> list[dict]:
    """Every company with its question count, round count and questions per topic."""
    found: dict[str, dict] = {}
    for q in _merged():
        c = found.setdefault(q["company"].casefold(),
                             {"company": q["company"], "questions": 0, "rounds": set(), "topics": {}})
        c["questions"] += 1
        c["rounds"].add(q["round"].casefold())
        c["topics"][q["topic"]] = c["topics"].get(q["topic"], 0) + 1
    return [{**c, "rounds": len(c["rounds"])} for c in sorted(found.values(), key=lambda c: -c["questions"])]


def for_company(name: str) -> list[dict]:
    return [q for q in _merged() if q["company"].casefold() == name.strip().casefold()]
