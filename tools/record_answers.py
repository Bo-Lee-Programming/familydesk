"""Record the local model's real answers, so the no-install browser demo and the tests can replay them.

    python tools/record_answers.py --part week            the phone photos, the clean scans and the sample messages
    python tools/record_answers.py --part es|pt|vi|zh     explanations, letters and sample notes in one language
    python tools/record_answers.py --prune                drop answers nothing in the demo asks for any more

Needs Ollama with the model. Writes demo/recorded/answers.json: {key: answer}; the key is the question plus the uploaded
file's hash (noticelens/pipeline.py, answer_key). Nothing is edited by hand. A question already recorded is not asked again.
"""
import argparse
import json
import shutil
import sys
import tempfile
import time
from datetime import date
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "demo" / "recorded" / "answers.json"
TODAY = date(2026, 11, 22)
LANGS = ("es", "pt", "vi", "zh")


def load():
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"answers": {}}


def read_papers(app, samples):
    app.demo("empty", {})
    for which in ("photos", "docs"):
        from familydesk.app import demo_files
        for f in demo_files(which):
            r = app.demo("one", {"file": f})
            print(" ", f, r.get("kind") or r.get("error"), flush=True)
        if which == "photos":
            state = app.state()
    for text in samples["messages"]:
        app.ingest(text, "pasted text", "text", allow_duplicate=True)
    return state


def week_only(app, samples):
    """The demo family's week as the page loads it, plus the second sample message (a deadline already past)."""
    from familydesk.app import demo_files
    app.demo("empty", {})
    for f in demo_files("photos"):
        app.demo("one", {"file": f})
    r = app.ingest(samples["messages"][1], "pasted text", "text")
    app.handle("POST", f"/api/doc/{r['doc_id']}/child", {}, b'{"child": "Sofia Garcia"}')


def language(app, lang, samples):
    week_only(app, samples)
    fam = app.family()
    fam["language"] = lang
    for kid in fam["children"]:
        kid["activities"] = {"band": True}
    app.handle("POST", "/api/family", {}, json.dumps(fam).encode())
    st = app.state()
    items = [i for i in st["plan"] if i["deadline"] or i["amount"]] + [e for e in st["events"] if e["kind"] == "event"]
    asks = [{"task": q, "sentence": q} for d in st["docs"] for q in ((d["extras"] or {}).get("report") or {}).get("questions", [])]
    r = app.explain({"lang": lang, "items": [{"task": i["task"], "sentence": i["sentence"]} for i in items] + asks})
    print(" explained", sum(x["ok"] for x in r["items"]), "of", len(r["items"]), flush=True)
    for s in st["suggestions"]:
        code, body, _ = app.handle("GET", "/api/reply/questions", {"kind": s["kind"], "doc": s["doc_id"]}, b"")
        qs = json.loads(body)["questions"]
        choices = [(q["id"], [o["value"] for o in q["options"]]) for q in qs if q["type"] == "choice"]
        fixed = {q["id"]: [o["value"] for o in q["options"]] for q in qs if q["type"] == "multi"}
        fixed.update({q["id"]: True for q in qs if q["type"] == "yesno"})
        fixed.update({q["id"]: q["default"] for q in qs if q["type"] == "text"})
        for combo in product(*[v for _, v in choices]):
            r = app.draft({"kind": s["kind"], "doc": s["doc_id"], "answers": {**fixed, **dict(zip([c for c, _ in choices], combo))}})
            assert r.get("ok"), r
            if replies_wait(s["kind"], dict(zip([c for c, _ in choices], combo))):
                app.handle("POST", f"/api/reply/{r['id']}/state", {}, b'{"state": "sent"}')
                assert app.follow_up(r["id"]).get("ok"), s
        print(" letters", s["kind"], flush=True)
    doc = st["suggestions"][0]["doc_id"]
    for note in samples["notes"][lang]:
        r = app.draft({"kind": "late", "doc": doc, "answers": {"when": "tomorrow", "note": note}})
        print(" note", note, "->", r["english"].split("\n")[3:4], [c["name"] for c in r["checks"] if not c["ok"]], flush=True)


def replies_wait(kind, answers):
    from familydesk.week import asks_something
    return asks_something(kind, answers)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=("week",) + LANGS)
    ap.add_argument("--prune", action="store_true")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="fd_record_"))
    from familydesk import db
    db.DATA, db.DB = tmp, tmp / "record.db"
    from familydesk.app import App
    from noticelens import pipeline
    saved, used, asked, t0 = load(), {}, 0, time.time()
    known, ask = saved["answers"], pipeline._ask_ollama
    plain_call = pipeline._call

    def call(prompt, photo, as_json, temperature=0):
        nonlocal asked
        key = pipeline.answer_key(prompt, photo[0] if photo else None, as_json, temperature)
        if key not in known:
            if a.prune:
                raise SystemExit("not recorded yet: run every --part first\n" + prompt[:300])
            asked += 1
            known[key] = ask(prompt, photo[1]() if photo else None, as_json, temperature)
        used[key] = known[key]
        return known[key]
    pipeline._call = call
    samples = json.loads((ROOT / "demo" / "samples.json").read_text(encoding="utf-8"))
    app = App(TODAY)
    if a.part == "week" or a.prune:
        read_papers(app, samples)
    for lang in LANGS if a.prune else [a.part] if a.part in LANGS else []:
        print(lang, flush=True)
        language(app, lang, samples)
    pipeline._call = plain_call
    app.conn.close()
    shutil.rmtree(tmp, ignore_errors=True)
    saved = {"model": pipeline.MODEL, "today": TODAY.isoformat(),
             "note": "Real answers of the local model, replayed by the browser demo and the tests. Made by tools/record_answers.py.",
             "answers": dict(sorted((used if a.prune else known).items()))}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(saved, ensure_ascii=False, indent=0), encoding="utf-8", newline="\n")
    print(f"asked the model {asked} times, {len(saved['answers'])} answers saved, {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
