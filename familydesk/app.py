"""Every request the page makes, independent of how it arrives.

server.py calls App.handle() from a local web server; the no-install browser demo calls the same method from Python running
inside the page (web/worker.js). There is one implementation of the rules, not two.
"""
import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qsl

from noticelens import pipeline

from . import db, intake, replies, week

DEMO = Path(__file__).resolve().parents[1] / "demo"
AI_OFF = ("service_down", "model_not_installed", "not_recorded")
SAFE_CHILD = re.compile(r"[a-z][a-z ]{1,24}")


def _image_type(raw):
    return "image/jpeg" if raw[:3] == b"\xff\xd8\xff" else "image/png"


class App:
    def __init__(self, today=None, phone_url=None):
        self.conn, self.fixed_today, self.phone_url = db.connect(), today, phone_url
        self.start_day = today
        self.uploads = db.DATA / "uploads"

    def today(self):
        return self.fixed_today or date.today()

    def family(self):
        fam = db.get_family(self.conn)
        if not fam:
            fam = json.loads((DEMO / "family.json").read_text(encoding="utf-8"))
            db.set_family(self.conn, fam)
        return fam

    def state(self):
        self.family()
        return week.build(self.conn, self.today())

    def _doc(self, st, doc_id):
        return next(d for d in st["docs"] if d["id"] == int(doc_id))

    # ---------- papers
    def _upload_path(self, doc_id, source):
        return self.uploads / f"{doc_id}.{'img' if source == 'photo' else 'txt'}"

    def ingest(self, payload, name, source, child=None, allow_duplicate=False):
        raw = payload if isinstance(payload, bytes) else payload.encode("utf-8")
        h = hashlib.sha256(raw).hexdigest()
        if not allow_duplicate:
            same = self.conn.execute(f"SELECT id FROM docs WHERE hash = ? AND (error IS NULL OR error NOT IN {AI_OFF})", (h,)).fetchone()
            if same:
                return {"ok": False, "error": "duplicate", "doc_id": same["id"]}
        res = intake.ingest(self.conn, self.family(), payload, self.today(), source=source, filename=name, child_override=child)
        if res.get("doc_id"):
            self.conn.execute("UPDATE docs SET hash = ? WHERE id = ?", (h, res["doc_id"]))
            self.conn.commit()
            self.uploads.mkdir(parents=True, exist_ok=True)
            self._upload_path(res["doc_id"], source).write_bytes(raw)
        return res

    def _forget(self, doc_id):
        for sql in ("DELETE FROM items WHERE doc_id = ?", "DELETE FROM docs WHERE id = ?"):
            self.conn.execute(sql, (doc_id,))
        self.conn.commit()
        for src in ("photo", "text"):
            self._upload_path(doc_id, src).unlink(missing_ok=True)

    def retry(self, doc_id):
        """Read a paper again, e.g. after the AI was off when it was added."""
        row = self.conn.execute("SELECT source, filename, child FROM docs WHERE id = ?", (doc_id,)).fetchone()
        f = row and self._upload_path(doc_id, row["source"])
        if not row or not f.exists():
            return {"ok": False, "error": "not_found"}
        payload = f.read_bytes() if row["source"] == "photo" else f.read_text(encoding="utf-8")
        res = self.ingest(payload, row["filename"], row["source"], row["child"], allow_duplicate=True)
        # still offline: keep the original, drop the new failed copy
        self._forget(res["doc_id"] if res.get("error") in AI_OFF else doc_id)
        return res

    # ---------- letters
    def _store_letter(self, kind, doc, answers, r, followup_of=None):
        cur = self.conn.execute(
            "INSERT INTO replies (created, doc_id, child, kind, answers, english, back, checks, followup_of) VALUES (?,?,?,?,?,?,?,?,?)",
            (self.today().isoformat(), doc["id"], doc["child"], kind, json.dumps(answers), r["english"], r["back"],
             json.dumps({"checks": r["checks"], "guide": r["guide"]}), followup_of))
        self.conn.commit()
        return {**r, "all_ok": r["ok"], "ok": True, "id": cur.lastrowid}

    def _gen(self, prompt, temp):
        return pipeline._call(prompt, None, False, temp)

    def draft(self, body):
        st = self.state()
        doc = self._doc(st, body["doc"])
        try:
            r = replies.compose(body["kind"], body.get("answers", {}), doc, st, st["family"], self._gen, self.today())
        except replies.AnswerNeeded as e:
            return {"ok": False, "error": str(e)}
        except pipeline.ServiceDown as e:
            return {"ok": False, "error": "service_down", "detail": str(e)}
        return self._store_letter(body["kind"], doc, body.get("answers", {}), r)

    def follow_up(self, reply_id):
        """The one follow-up letter for a request the school has not answered."""
        st = self.state()
        w = next((x for x in st["waiting"] if x["reply_id"] == reply_id), None)
        if not w or w["followup_sent_on"]:
            return {"ok": False, "error": "no_follow_up"}
        first = next(r for r in st["replies"] if r["id"] == reply_id)
        doc = self._doc(st, first["doc_id"])
        try:
            r = replies.follow_up(first, doc, st, st["family"], self._gen, self.today())
        except pipeline.ServiceDown as e:
            return {"ok": False, "error": "service_down", "detail": str(e)}
        self.conn.execute("DELETE FROM replies WHERE followup_of = ? AND state = 'draft'", (reply_id,))
        return self._store_letter("followup", doc, {}, r, followup_of=reply_id)

    # ---------- routes
    def answer(self, method, url, body=b""):
        """One request -> (status, body, content type). Never raises: the page shows the message."""
        path, _, query = url.partition("?")
        try:
            return self.handle(method, path, dict(parse_qsl(query)), body)
        except Exception as e:
            return 200, json.dumps({"ok": False, "error": "server_error", "detail": repr(e)}).encode(), "application/json"

    def handle(self, method, path, q, body):
        """-> (status, body, content type). body is bytes; q the query as a dict."""
        def js():
            return json.loads(body or b"{}")

        def ok(x, code=200):
            return code, json.dumps(x, ensure_ascii=False, default=str).encode(), "application/json"
        m = re.fullmatch(r"/api/(doc|item|reply)/(\d+)/(\w+)", path)
        kind, num, verb = (m.group(1), int(m.group(2)), m.group(3)) if m else (None, None, None)
        if method == "GET":
            if path == "/api/health":
                return ok(pipeline.health())
            if path == "/api/info":
                return ok({"phone_url": self.phone_url, "today": self.today().isoformat(), "demo_day": bool(self.fixed_today),
                           "recorded": pipeline.RECORDED is not None,
                           "samples": json.loads((DEMO / "samples.json").read_text(encoding="utf-8"))})
            if path == "/api/state":
                return ok(self.state())
            if path == "/api/reply/questions":
                st = self.state()
                return ok({"questions": replies.questions(q["kind"], self._doc(st, q["doc"]), st, st["family"])})
            if kind == "doc" and verb == "image":
                f = self._upload_path(num, "photo")
                return (200, f.read_bytes(), _image_type(f.read_bytes())) if f.exists() else ok({"error": "no image"}, 404)
            return ok({"error": "not found"}, 404)

        if path == "/api/capture":
            if not 0 < len(body) <= 15_000_000:
                return ok({"ok": False, "error": "bad_size"}, 400)
            return ok(self.ingest(body, q.get("name", "photo"), "photo", q.get("child") or None))
        if path == "/api/paste":
            return ok(self.ingest(js().get("text", ""), "pasted text", "text", js().get("child") or None))
        if kind == "doc" and verb == "retry":
            return ok(self.retry(num))
        if kind == "doc" and verb == "child":
            intake.set_child(self.conn, num, js().get("child"))
            return ok({"ok": True})
        if kind == "doc" and verb == "delete":
            self._forget(num)
            return ok({"ok": True})
        if kind == "item" and verb == "state":
            self.conn.execute("UPDATE items SET state = ? WHERE id = ?", (js().get("state", "open"), num))
            self.conn.commit()
            return ok({"ok": True})
        if path == "/api/group":  # "Is Daniel in the band?" -> remembered in the family profile
            a, fam = js(), self.family()
            kid = next((k for k in fam["children"] if k["name"] == a.get("child")), None)
            if not kid or not SAFE_CHILD.fullmatch(a.get("group", "")) or a.get("yes") not in (True, False, None):
                return ok({"ok": False, "error": "server_error"}, 400)
            kid.setdefault("activities", {})[a["group"]] = a["yes"]
            db.set_family(self.conn, fam)
            return ok({"ok": True})
        if path == "/api/reply/draft":
            return ok(self.draft(js()))
        if kind == "reply" and verb == "followup":
            return ok(self.follow_up(num))
        if kind == "reply" and verb == "state":
            state = js().get("state", "sent")
            if state not in ("draft", "sent", "answered"):
                return ok({"ok": False, "error": "server_error"}, 400)
            self.conn.execute("UPDATE replies SET state = ?, sent_on = CASE WHEN ? = 'sent' THEN ? ELSE sent_on END WHERE id = ?",
                              (state, state, self.today().isoformat(), num))
            self.conn.commit()
            return ok({"ok": True})
        if path == "/api/explain":
            return ok(self.explain(js()))
        if path == "/api/family":
            db.set_family(self.conn, js())
            return ok({"ok": True})
        if path.startswith("/api/demo/"):
            return ok(self.demo(path.rsplit("/", 1)[1], js()))
        return ok({"error": "not found"}, 404)

    def explain(self, body):
        key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
        cache = db.DATA / "cache" / f"x_{key}.json"
        if cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))
        res = pipeline.explain_items(body.get("items", []), body.get("lang", ""), today=self.today())
        if res.get("ok"):
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        return res

    # ---------- the fictional Garcia family
    def demo(self, what, body):
        fam = json.loads((DEMO / "family.json").read_text(encoding="utf-8"))
        if what in ("files", "empty"):
            db.reset(self.conn, fam)
            self.fixed_today = self.start_day
            return {"ok": True, "files": demo_files(body.get("set", "docs")) if what == "files" else []}
        if what == "one":
            f = (DEMO / body["file"]).resolve()
            if DEMO not in f.parents or not f.is_file():
                return {"ok": False, "error": "bad_file"}
            photo = f.suffix in (".png", ".jpg")
            return self.ingest(f.read_bytes() if photo else f.read_text(encoding="utf-8"), f.name, "photo" if photo else "text",
                               allow_duplicate=True)
        if what == "later" and self.fixed_today:  # only with a fixed demo day: let some days pass
            self.fixed_today += timedelta(days=min(7, max(1, int(body.get("days", 3)))))
            return {"ok": True, "today": self.fixed_today.isoformat()}
        return {"ok": False, "error": "server_error"}


def demo_files(which):
    docs = sorted((DEMO / "docs").iterdir())
    if which == "photos":  # phone-style photos, plus the blurry one and the pasted message
        docs = sorted((DEMO / "photos").glob("*.jpg")) + [f for f in docs if f.stem == "blurry" or f.suffix == ".txt"]
    return [f.relative_to(DEMO).as_posix() for f in docs]
