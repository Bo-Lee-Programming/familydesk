"""Local SQLite storage. Everything stays in data/ on this computer."""
import json
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
DB = DATA / "familydesk.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS family (id INTEGER PRIMARY KEY CHECK (id = 1), json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS docs (
  id INTEGER PRIMARY KEY, received TEXT, source TEXT, filename TEXT, kind TEXT, kind_info TEXT,
  child TEXT, child_info TEXT, letter_date TEXT, transcript TEXT, analysis TEXT, extras TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY, doc_id INTEGER, child TEXT, kind TEXT, task TEXT, deadline TEXT, time TEXT,
  amount REAL, required INTEGER, condition TEXT, label TEXT, how TEXT, sentence TEXT, data TEXT,
  state TEXT DEFAULT 'open', note TEXT);
CREATE TABLE IF NOT EXISTS replies (
  id INTEGER PRIMARY KEY, created TEXT, item_id INTEGER, doc_id INTEGER, child TEXT, kind TEXT,
  answers TEXT, english TEXT, back TEXT, checks TEXT, state TEXT DEFAULT 'draft');
"""


def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    cols = {r[1] for r in c.execute("PRAGMA table_info(docs)")}
    if "hash" not in cols:  # added later: detect the same photo added twice
        c.execute("ALTER TABLE docs ADD COLUMN hash TEXT")
    cols = {r[1] for r in c.execute("PRAGMA table_info(replies)")}
    for col, typ in (("sent_on", "TEXT"), ("followup_of", "INTEGER")):  # added later: waiting on the school
        if col not in cols:
            c.execute(f"ALTER TABLE replies ADD COLUMN {col} {typ}")
    return c


def rows(c, sql, *args):
    out = []
    for r in c.execute(sql, args):
        d = dict(r)
        for k in ("kind_info", "child_info", "analysis", "extras", "data", "answers", "checks"):
            if k in d and d[k]:
                d[k] = json.loads(d[k])
        out.append(d)
    return out


def get_family(c):
    r = c.execute("SELECT json FROM family WHERE id = 1").fetchone()
    return json.loads(r["json"]) if r else None


def set_family(c, fam):
    c.execute("INSERT OR REPLACE INTO family (id, json) VALUES (1, ?)", (json.dumps(fam),))
    c.commit()


def reset(c, fam):
    for t in ("docs", "items", "replies"):
        c.execute(f"DELETE FROM {t}")
    set_family(c, fam)
    c.commit()
