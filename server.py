"""FamilyDesk local server (Python standard library + Pillow; AI through a local Ollama).

    python server.py                       -> http://127.0.0.1:8770
    python server.py --lan                 -> also reachable from a phone on the same Wi-Fi
    python server.py --today 2026-11-22    -> fixed "today" for reproducible demos

Data stays in ./data (SQLite + the photos you add).
"""
import argparse
import hashlib
import json
import mimetypes
import re
import socket
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from familydesk import db, intake, replies, week  # noqa: E402
from noticelens import pipeline  # noqa: E402

STATIC = HERE / "static"
DEMO = HERE / "demo"
UPLOADS = db.DATA / "uploads"
LOCK = threading.Lock()
CONN = db.connect()
TODAY = None
PHONE_URL = None


def today():
    return TODAY or date.today()


def gen(prompt, temp):
    return pipeline._call(prompt, None, False, temp)


def family():
    fam = db.get_family(CONN)
    if not fam:
        fam = json.loads((DEMO / "family.json").read_text(encoding="utf-8"))
        db.set_family(CONN, fam)
    return fam


def ingest_file(payload, name, source, child=None, allow_duplicate=False):
    raw = payload if isinstance(payload, bytes) else payload.encode("utf-8")
    h = hashlib.sha256(raw).hexdigest()
    if not allow_duplicate:
        same = CONN.execute("SELECT id FROM docs WHERE hash = ? AND (error IS NULL OR error NOT IN ('service_down','model_not_installed'))",
                            (h,)).fetchone()
        if same:
            return {"ok": False, "error": "duplicate", "doc_id": same["id"]}
    res = intake.ingest(CONN, family(), payload, today(), source=source, filename=name, child_override=child)
    if res.get("doc_id"):
        CONN.execute("UPDATE docs SET hash = ? WHERE id = ?", (h, res["doc_id"]))
        CONN.commit()
        UPLOADS.mkdir(parents=True, exist_ok=True)
        (UPLOADS / f"{res['doc_id']}.{'img' if source == 'photo' else 'txt'}").write_bytes(raw)
    return res


def warm_up():
    """Load the model into memory at start so the family's first photo is not the slow one."""
    try:
        pipeline._call("Reply with OK.", None, False)
        print("model warmed up", flush=True)
    except Exception as e:  # AI not running yet: the page will say so
        print("warm-up skipped:", e, flush=True)


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("application/json", "text/")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def do_GET(self):
        path, _, query = self.path.partition("?")
        q = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        if path == "/api/health":
            return self._send(200, pipeline.health())
        if path == "/api/info":
            return self._send(200, {"phone_url": PHONE_URL, "today": today().isoformat()})
        if path == "/api/state":
            with LOCK:
                return self._send(200, week.build(CONN, today()))
        if path == "/api/reply/questions":
            with LOCK:
                st = week.build(CONN, today())
                doc = next(d for d in st["docs"] if d["id"] == int(q["doc"]))
                return self._send(200, {"questions": replies.questions(q["kind"], doc, st, st["family"])})
        m = re.fullmatch(r"/api/doc/(\d+)/image", path)
        if m:
            f = UPLOADS / f"{m.group(1)}.img"
            if f.exists() and f.read_bytes()[:3] == bytes([0xFF, 0xD8, 0xFF]):  # JPEG
                return self._send(200, f.read_bytes(), "image/jpeg")
            return self._send(200, f.read_bytes(), "image/png") if f.exists() else self._send(404, {"error": "no image"})
        f = STATIC / (path.lstrip("/") or "index.html")
        if f.is_file() and STATIC in f.resolve().parents:
            return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self._send(404, {"error": "not found"})

    def do_POST(self):
        path, _, query = self.path.partition("?")
        q = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        try:
            with LOCK:
                return self._post(path, q)
        except Exception as e:  # never drop the connection; the page shows the message
            return self._send(200, {"ok": False, "error": "server_error", "detail": repr(e)})

    def _post(self, path, q):
        if path == "/api/capture":
            n = int(self.headers.get("Content-Length", 0))
            if n <= 0 or n > 15_000_000:
                return self._send(400, {"ok": False, "error": "bad_size"})
            data = self.rfile.read(n)
            return self._send(200, ingest_file(data, q.get("name", "photo"), "photo", q.get("child") or None))
        if path == "/api/paste":
            body = self._json()
            return self._send(200, ingest_file(body.get("text", ""), "pasted text", "text", body.get("child") or None))
        m = re.fullmatch(r"/api/doc/(\d+)/retry", path)
        if m:  # read a paper again, e.g. after the AI was off when it was added
            i = int(m.group(1))
            row = CONN.execute("SELECT source, filename, child FROM docs WHERE id = ?", (i,)).fetchone()
            f = UPLOADS / f"{i}.{'img' if row['source'] == 'photo' else 'txt'}"
            if not row or not f.exists():
                return self._send(200, {"ok": False, "error": "not_found"})
            payload = f.read_bytes() if row["source"] == "photo" else f.read_text(encoding="utf-8")
            res = ingest_file(payload, row["filename"], row["source"], row["child"], allow_duplicate=True)
            if res.get("ok") or res.get("error") not in ("service_down", "model_not_installed"):
                CONN.execute("DELETE FROM items WHERE doc_id = ?", (i,))
                CONN.execute("DELETE FROM docs WHERE id = ?", (i,))
                CONN.commit()
                f.unlink(missing_ok=True)
            else:  # still offline: keep the original, drop the new failed copy
                CONN.execute("DELETE FROM docs WHERE id = ?", (res["doc_id"],))
                CONN.commit()
            return self._send(200, res)
        m = re.fullmatch(r"/api/doc/(\d+)/child", path)
        if m:
            intake.set_child(CONN, int(m.group(1)), self._json().get("child"))
            return self._send(200, {"ok": True})
        m = re.fullmatch(r"/api/doc/(\d+)/delete", path)
        if m:
            i = int(m.group(1))
            CONN.execute("DELETE FROM items WHERE doc_id = ?", (i,))
            CONN.execute("DELETE FROM docs WHERE id = ?", (i,))
            CONN.commit()
            (UPLOADS / f"{i}.img").unlink(missing_ok=True)
            return self._send(200, {"ok": True})
        m = re.fullmatch(r"/api/item/(\d+)/state", path)
        if m:
            CONN.execute("UPDATE items SET state = ? WHERE id = ?", (self._json().get("state", "open"), int(m.group(1))))
            CONN.commit()
            return self._send(200, {"ok": True})
        if path == "/api/reply/draft":
            body = self._json()
            st = week.build(CONN, today())
            doc = next(d for d in st["docs"] if d["id"] == int(body["doc"]))
            try:
                r = replies.compose(body["kind"], body.get("answers", {}), doc, st, st["family"], gen)
            except pipeline.ServiceDown as e:
                return self._send(200, {"ok": False, "error": "service_down", "detail": str(e)})
            cur = CONN.execute("INSERT INTO replies (created, doc_id, child, kind, answers, english, back, checks)"
                               " VALUES (datetime('now'),?,?,?,?,?,?,?)",
                               (doc["id"], doc["child"], body["kind"], json.dumps(body.get("answers", {})), r["english"],
                                r["back"], json.dumps({"checks": r["checks"], "guide": r["guide"]})))
            CONN.commit()
            return self._send(200, {"ok": True, "id": cur.lastrowid, **r})
        m = re.fullmatch(r"/api/reply/(\d+)/state", path)
        if m:
            CONN.execute("UPDATE replies SET state = ? WHERE id = ?", (self._json().get("state", "sent"), int(m.group(1))))
            CONN.commit()
            return self._send(200, {"ok": True})
        if path == "/api/explain":
            body = self._json()
            key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
            cache = db.DATA / "cache" / f"x_{key}.json"
            if cache.exists():
                return self._send(200, json.loads(cache.read_text(encoding="utf-8")))
            res = pipeline.explain_items(body.get("items", []), body.get("lang", ""), today=today())
            if res.get("ok"):
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
            return self._send(200, res)
        if path == "/api/family":
            db.set_family(CONN, self._json())
            return self._send(200, {"ok": True})
        if path == "/api/demo/load":
            fam = json.loads((DEMO / "family.json").read_text(encoding="utf-8"))
            db.reset(CONN, fam)
            out = []
            for f in sorted((DEMO / "docs").iterdir()):
                photo = f.suffix in (".png", ".jpg")
                out.append(ingest_file(f.read_bytes() if photo else f.read_text(encoding="utf-8"), f.name,
                                       "photo" if photo else "text"))
            return self._send(200, {"ok": True, "loaded": len(out)})
        if path == "/api/demo/files":  # the page loads the demo one paper at a time, showing progress
            fam = json.loads((DEMO / "family.json").read_text(encoding="utf-8"))
            db.reset(CONN, fam)
            src = self._json().get("set", "docs")
            if src == "photos":
                files = sorted((DEMO / "photos").glob("*.jpg")) + [f for f in sorted((DEMO / "docs").iterdir())
                                                                    if f.stem == "blurry" or f.suffix == ".txt"]
            else:
                files = sorted((DEMO / "docs").iterdir())
            return self._send(200, {"ok": True, "files": [f.relative_to(DEMO).as_posix() for f in files]})
        if path == "/api/demo/one":
            f = (DEMO / self._json()["file"]).resolve()
            if DEMO not in f.parents or not f.is_file():
                return self._send(400, {"ok": False, "error": "bad_file"})
            photo = f.suffix in (".png", ".jpg")
            return self._send(200, ingest_file(f.read_bytes() if photo else f.read_text(encoding="utf-8"), f.name,
                                               "photo" if photo else "text", allow_duplicate=True))
        if path == "/api/demo/empty":
            db.reset(CONN, json.loads((DEMO / "family.json").read_text(encoding="utf-8")))
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not found"})


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    global TODAY, PHONE_URL
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--lan", action="store_true")
    ap.add_argument("--today")
    a = ap.parse_args()
    TODAY = date.fromisoformat(a.today) if a.today else None
    if a.lan:
        PHONE_URL = f"http://{lan_ip()}:{a.port}"
    family()
    threading.Thread(target=warm_up, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0" if a.lan else "127.0.0.1", a.port), H)
    print(f"FamilyDesk on http://127.0.0.1:{a.port}" + (f"  (phone: {PHONE_URL})" if PHONE_URL else ""),
          f"| model {pipeline.MODEL} at {pipeline.OLLAMA_URL}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
