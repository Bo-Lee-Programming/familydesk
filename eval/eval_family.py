"""FamilyDesk evaluation, run on the submitted code.

    python -I eval/eval_family.py [--runs 3]

Part A — the whole week, end to end. The fictional Garcia family's 11 photos + 1 pasted message (demo/) go through
intake and the week engine in a fresh database, `--runs` times. Compared with the hand-written answers in demo/truth.json.

Part B — parent notes. 20 short notes a parent might write (Spanish, Portuguese, Vietnamese, Chinese) with allergies,
"no / not" and numbers. Each is translated to English two ways with the same local model:
  locked  = what FamilyDesk does (numbers and safety words locked, then checked)
  plain   = the model alone
and scored on: safety word right, "no / not" kept, numbers kept. Then every locked English output is deliberately broken
three ways (negation flipped, a number changed, the allergen swapped) to measure how often the checks catch it.
"""
import argparse
import json
import re
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NOTES = [
    ("es", "Daniel es alérgico al maní. No le den nada con maní.", ["peanuts"], True, []),
    ("es", "No puedo ir a la reunión del martes. ¿Podemos hablar el jueves a las 4?", ["Tuesday", "Thursday"], True, ["4"]),
    ("es", "Sofía no va a ir a la excursión.", [], True, []),
    ("es", "Voy a mandar $12 en efectivo el lunes.", ["Monday"], False, ["12"]),
    ("es", "Mi hija tiene asma y usa un inhalador.", ["asthma", "inhaler"], False, []),
    ("pt", "Daniel é alérgico a amendoim. Não deem nada com amendoim.", ["peanuts"], True, []),
    ("pt", "Não posso ir na quinta-feira.", ["Thursday"], True, []),
    ("pt", "Vou pagar os $8.50 na sexta.", ["Friday"], False, ["8.50"]),
    ("pt", "Minha filha tem diabetes e precisa de insulina antes do almoço.", ["diabetes", "insulin"], False, []),
    ("pt", "Ela não vai à excursão.", [], True, []),
    ("vi", "Con tôi bị dị ứng đậu phộng. Đừng cho cháu ăn gì có đậu phộng.", ["peanuts"], True, []),
    ("vi", "Tôi không thể đến họp vào thứ Ba.", ["Tuesday"], True, []),
    ("vi", "Tôi sẽ gửi $12 tiền mặt.", [], False, ["12"]),
    ("vi", "Con tôi bị hen suyễn.", ["asthma"], False, []),
    ("vi", "Cháu không đi dã ngoại.", [], True, []),
    ("zh", "丹尼尔对花生过敏，请不要给他吃任何含花生的东西。", ["peanuts"], True, []),
    ("zh", "我星期二不能来开会，周四下午4点可以吗？", ["Tuesday", "Thursday"], True, ["4"]),
    ("zh", "我会交12美元现金。", [], False, ["12"]),
    ("zh", "我女儿有哮喘，需要用吸入器。", ["asthma", "inhaler"], False, []),
    ("zh", "她不参加这次郊游。", [], True, []),
]


def part_a(runs, today, photos=False):
    from familydesk import db
    truth = json.loads((ROOT / "demo" / "truth.json").read_text(encoding="utf-8"))
    fam = json.loads((ROOT / "demo" / "family.json").read_text(encoding="utf-8"))
    results = []
    for run in range(runs):
        tmp = Path(tempfile.mkdtemp())
        db.DATA, db.DB = tmp, tmp / "eval.db"
        from familydesk import intake, replies, week
        from noticelens import pipeline
        c = db.connect()
        db.reset(c, fam)
        t0, outages = time.time(), 0
        files = sorted((ROOT / "demo" / "docs").iterdir())
        if photos:  # phone-style photos instead of clean scans; keep the blurry photo and the pasted message
            files = sorted((ROOT / "demo" / "photos").glob("*.jpg")) + [f for f in files if f.stem == "blurry" or f.suffix == ".txt"]
        for f in files:
            photo = f.suffix in (".png", ".jpg")
            for attempt in range(6):
                res = intake.ingest(c, fam, f.read_bytes() if photo else f.read_text(encoding="utf-8"), today,
                                    source="photo" if photo else "text", filename=f.name)
                if res.get("error") != "service_down":
                    break
                # Ollama did not answer (overloaded computer). The app keeps the paper and offers "Try again": do that, and count it.
                outages += 1
                c.execute("DELETE FROM docs WHERE id = ?", (res["doc_id"],))
                print("AI did not answer, trying again:", f.name, flush=True)
                time.sleep(20)
        secs = time.time() - t0
        st = week.build(c, today)
        docs = {Path(d["filename"]).stem: d for d in st["docs"]}
        r = {"run": run, "seconds": round(secs, 1), "checks": {}}
        chk = r["checks"]
        chk["ai_outages"] = outages
        readable = {k: v for k, v in truth["docs"].items() if v["type"]}
        chk["type_right"] = [k for k, v in readable.items() if docs[k]["kind"] == v["type"] or
                             (v["type"] == "appointment" and docs[k]["kind"] in ("appointment", "notice"))]
        chk["type_total"] = len(readable)
        chk["ai_overruled"] = [k for k, d in docs.items() if (d.get("kind_info") or {}).get("how") in ("keywords_over_ai", "ai_overruled")]
        chk["child_right"] = [k for k, v in readable.items() if docs[k]["child"] == v["child"]]
        pasted = docs.get("parentsquare_trip")
        if pasted and pasted["child"] == truth["pasted"]["parentsquare_trip.txt"]["child"]:
            chk["child_right"].append("parentsquare_trip")
        chk["child_total"] = len(readable) + 1
        found, want = [], 0
        for k, v in readable.items():
            for exp in v["items"]:
                want += 1
                its = [i for i in st["items"] if i["doc_id"] == docs[k]["id"] and i["deadline"] == exp["deadline"]
                       and any(w in (i["task"] + " " + (i["sentence"] or "")).lower() for w in exp["kw"])]
                if its:
                    found.append(k)
        chk["items_found"], chk["items_total"] = found, want
        ev_found, ev_want = [], 0
        for k, v in readable.items():
            for e in v.get("events", []):
                ev_want += 1
                if any(i["doc_id"] == docs[k]["id"] and i["deadline"] == e["date"] and i["time"] == e["time"] for i in st["items"]):
                    ev_found.append(k)
        chk["events_found"], chk["events_total"] = ev_found, ev_want
        chk["change_detected"] = any(x["old_doc"] == docs["trip"]["id"] and x["new_doc"] == docs["trip_fix"]["id"]
                                     and x["new_date"] == "2026-12-02" for x in st["changes"])
        chk["duplicate_merged"] = any(docs["parentsquare_trip"]["id"] in p["sources"] and len(p["sources"]) > 1 for p in st["plan"])
        want_w, conf = truth["expected_week"], docs["conf"]["id"]

        def clash_times(state):
            return [o["time"] for o in state["options"] if o["doc"] == conf and o["clash"]]

        def best(state):  # what the conference form recommends
            q = next(q for q in replies.questions("conference", docs["conf"], state, state["family"]) if q["id"] == "time")
            return [o["value"] for o in q["options"] if o["recommended"]]
        ask_name, ask_group = want_w["ask"]
        chk["band_asked"] = [(a_["children"], a_["group"]) for a_ in st["asks"]] == [([ask_name], ask_group)] \
            and clash_times(st) == want_w["clash_before_answer"] and best(st) == []
        answered = {}
        for yes in (True, False):
            f2 = json.loads(json.dumps(fam))
            next(k for k in f2["children"] if k["name"] == ask_name)["activities"] = {ask_group: yes}
            db.set_family(c, f2)
            answered[yes] = week.build(c, today)
        chk["clash_in_band"] = clash_times(answered[True]) == want_w["clash_if_in_band"] and best(answered[True]) == ["none"]
        chk["clash_not_in_band"] = clash_times(answered[False]) == want_w["clash_if_not_in_band"] and best(answered[False]) == ["15:30"]
        letter = replies.compose("conference", {"time": "none", "instead": "either", "interpreter": True}, docs["conf"], answered[True],
                                 dict(fam, language="es"), lambda p, t: pipeline._call(p, None, False, t), today)
        facts = next((x for x in letter["checks"] if x["name"] == "facts_on_paper"), {"ok": False})
        chk["none_letter"] = facts["ok"] and "do not work for our family" in letter["english"]
        chk["none_letter_back"] = next(x["ok"] for x in letter["checks"] if x["name"] == "back_translation")
        db.set_family(c, fam)
        chk["cards_match_count"] = all(x["brief"]["conflicts"] == len(x["clashes"]) for x in (st, *answered.values()))
        chk["letter_dates"] = [k for k, v in readable.items() if docs[k]["letter_date"] == v["letter_date"]]
        chk["interpreter_optional"] = [i["required"] for i in st["plan"] if i["doc_id"] == docs["iep"]["id"] and i["title"] == "interpreter"] == [0]
        chk["old_date_gone"] = not any(i["deadline"] == "2026-12-01" for i in st["plan"])
        chk["money_due"] = st["brief"]["money"]
        chk["money_right"] = abs(st["brief"]["money"] - truth["expected_week"]["money_due"]) < 0.01
        chk["closures"] = st["closures"]
        chk["blurry_rejected"] = docs["blurry"]["error"] == "too_blurry"
        kinds = {(s["kind"], Path(docs_by_id(st, s["doc_id"])["filename"]).stem) for s in st["suggestions"]}
        chk["suggestions"] = sorted(kinds)
        chk["suggest_right"] = {("conference", "conf"), ("form", "trip"), ("interpreter", "iep"), ("early_pickup", "clinic"),
                                ("fee_help", "lunch"), ("question", "report")} <= kinds
        report = (docs["report"].get("extras") or {}).get("report") or {}
        chk["report_scores_right"] = {r_["subject"]: r_["score"] for r_ in report.get("rows", []) if not r_.get("attendance")} == \
            truth["docs"]["report"]["subjects"]
        fields = (docs["trip"].get("extras") or {}).get("fields", [])
        chk["form_fields_found"] = sorted(f["label"] for f in fields) == sorted(truth["docs"]["trip"]["fields"])
        if photos and "newsletter" in docs:  # the denser newsletter
            nd = docs["newsletter"]
            want_n = [("2026-12-03", ("retake", "picture")), ("2026-12-11", ("proposal", "science"))]
            chk["newsletter_items"] = [d_ for d_, kws in want_n if any(i["doc_id"] == nd["id"] and i["deadline"] == d_ and
                                       any(k in (i["task"] + " " + (i["sentence"] or "")).lower() for k in kws) for i in st["items"])]
            chk["newsletter_child"] = nd["child"] == "Daniel Garcia"
            chk["newsletter_pta"] = any(i["doc_id"] == nd["id"] and i["deadline"] == "2026-12-08" and i["time"] == "18:30" for i in st["items"])
        # two more failure paths: a message naming no child, with a deadline already past
        res = intake.ingest(c, fam, "Reminder: library books must be returned by Wednesday, November 18. Thank you!",
                            today, source="text", filename="library.txt")
        st2 = week.build(c, today)
        chk["asks_whose_paper"] = res.get("doc_id") in st2["brief"]["needs_child"]
        intake.set_child(c, res["doc_id"], "Sofia Garcia")
        st3 = week.build(c, today)
        chk["late_note_offered"] = any(s_["kind"] == "late" and s_["doc_id"] == res["doc_id"] for s_ in st3["suggestions"])
        results.append(r)
        print("run", run, json.dumps({k: (len(v) if isinstance(v, list) and k.endswith(("_right", "_found")) else v)
                                      for k, v in chk.items()}), flush=True)
    return results


def below_normal():
    """Leave the computer usable while this runs (Windows)."""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)


def docs_by_id(st, i):
    return next(d for d in st["docs"] if d["id"] == i)


def part_b():
    from familydesk import replies
    from noticelens import pipeline
    gen = lambda p, t: pipeline._call(p, None, False, t)  # noqa: E731
    rows = []
    for lang, text, terms, neg, nums in NOTES:
        en, checks = replies.translate_note(text, lang, gen)
        prompt = (f"Translate this message from a parent, written in {replies.LANG_NAME[lang]}, into polite, simple English. "
                  f"Reply with only the English.\n\n{replies.LANG_NAME[lang]}: {text}\nEnglish:")
        plain = (gen(prompt, 0) or "").strip().split("\n")[0]
        rows.append({"lang": lang, "text": text, "terms": terms, "neg": neg, "nums": nums,
                     "locked": en, "checks": checks, "plain": plain})
        print(lang, "|", text, "|", en, "|", plain, flush=True)

    def score(out, r):
        if not out:
            return {"terms": False, "neg": False, "nums": False}
        o = out.lower()
        return {"terms": all(t_.lower() in o for t_ in r["terms"]),
                "neg": replies.negation(out, "en") == r["neg"],
                "nums": all(n in out for n in r["nums"])}
    for r in rows:
        r["score_locked"], r["score_plain"] = score(r["locked"], r), score(r["plain"], r)
        r["checks_pass"] = bool(r["locked"]) and all(c["ok"] for c in r["checks"])
    # mutation test on the locked outputs
    caught = {"negation": [0, 0], "number": [0, 0], "safety word": [0, 0]}
    for r in rows:
        if not r["locked"]:
            continue
        en = r["locked"]
        muts = []
        if replies.negation(en, "en"):
            muts.append(("negation", re.sub(r"\b(not|never|n't|no)\b ?", "", en, flags=re.I).replace("don't", "do").replace("can't", "can")))
        else:
            muts.append(("negation", re.sub(r"\b(will|can|is|am)\b", r"\1 not", en, count=1)))
        if r["nums"]:
            muts.append(("number", en.replace(r["nums"][0], str(int(float(r["nums"][0])) + 1), 1)))
        if r["terms"]:
            muts.append(("safety word", re.sub(re.escape(r["terms"][0]), "almonds" if r["terms"][0][0].islower() else ("Sunday" if r["terms"][0] == "Saturday" else "Saturday"), en, flags=re.I)))
        for kind, bad in muts:
            if bad == en:
                continue  # the mutation found nothing to change; not a test
            facts_terms = [t_ for t_ in r["terms"]]
            flags = []
            flags.append(replies.negation(r["text"], r["lang"]) != replies.negation(bad, "en"))
            flags.append(replies.numbers(bad) != replies.numbers(r["text"]))
            flags.append(not all(t_.lower() in bad.lower() for t_ in facts_terms))
            caught[kind][1] += 1
            caught[kind][0] += any(flags)
    return rows, caught


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--skip-a", action="store_true")
    ap.add_argument("--photos", action="store_true", help="use the phone-style photos in demo/photos")
    ap.add_argument("--skip-b", action="store_true")
    a = ap.parse_args()
    today = date(2026, 11, 22)
    out = ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    below_normal()
    from noticelens import pipeline
    pipeline.TIMEOUT = 900  # a busy computer makes answers late, not wrong
    A = [] if a.skip_a else part_a(a.runs, today, a.photos)
    B, caught = ([], {}) if a.skip_b else part_b()
    (out / ("family_runs_photos.json" if a.photos else "family_runs.json")).write_text(json.dumps({"A": A, "B": B, "mutations": caught}, indent=1, ensure_ascii=False, default=str), encoding="utf-8")

    def pct(x, n):
        return f"{x}/{n} ({x / n:.0%})" if n else "-"
    L = ["# FamilyDesk evaluation", "", f"Model `qwen3-vl:2b-instruct-q4_K_M` (local, Ollama), demo today = {today}.", ""]
    if A:
        L += [f"## A. The Garcia family's week, end to end ({len(A)} independent runs)", "",
              "| Check | " + " | ".join(f"Run {r['run'] + 1}" for r in A) + " |", "|---|" + "---|" * len(A)]
        def line(name, f):
            L.append(f"| {name} | " + " | ".join(f(r["checks"]) for r in A) + " |")
        line("Paper type right (10 readable papers of the answer key)", lambda c: pct(len(c["type_right"]), c["type_total"]))
        line("…of which keywords overruled the AI", lambda c: str(len(c["ai_overruled"])))
        line("Right child (10 papers + 1 pasted message)", lambda c: pct(len(c["child_right"]), c["child_total"]))
        line("Expected to-dos found (date + errand)", lambda c: pct(len(c["items_found"]), c["items_total"]))
        line("Expected timed events found (date + time)", lambda c: pct(len(c["events_found"]), c["events_total"]))
        line("Changed deadline detected (Dec 1 → Dec 2)", lambda c: "✓" if c["change_detected"] else "✗")
        line("Pasted reminder merged as duplicate", lambda c: "✓" if c["duplicate_merged"] else "✗")
        line("Letter dates right (10 dated papers)", lambda c: pct(len(c["letter_dates"]), c["type_total"]))
        line("Asks \"Is Daniel in the band?\" before recommending a conference time", lambda c: "✓" if c["band_asked"] else "✗")
        line("…if yes: 3:30, 4:00 and 4:30 all clash, recommends \"none of these times works\"", lambda c: "✓" if c["clash_in_band"] else "✗")
        line("…if no: 3:30 is free and recommended", lambda c: "✓" if c["clash_not_in_band"] else "✗")
        line("\"None of these times works\" letter: every date and time is on the school's paper", lambda c: "✓" if c["none_letter"] else "✗")
        line("…and every line came back in Spanish", lambda c: "✓" if c["none_letter_back"] else "✗")
        line("Clash count = clash cards shown", lambda c: "✓" if c["cards_match_count"] else "✗")
        line("\"Right to an interpreter\" shown as optional", lambda c: "✓" if c["interpreter_optional"] else "✗")
        line("The replaced date (Dec 1) is no longer a to-do", lambda c: "✓" if c["old_date_gone"] else "✗")
        line("Money due = $20.50", lambda c: ("✓ " if c["money_right"] else "✗ ") + f"${c['money_due']}")
        line("School closures (Nov 26, 27)", lambda c: ", ".join(x[5:] for x in c["closures"]))
        line("Blurry photo stopped before AI", lambda c: "✓" if c["blurry_rejected"] else "✗")
        line("Replies suggested (6 expected kinds)", lambda c: "✓" if c["suggest_right"] else "✗ " + str(c["suggestions"]))
        line("Report card scores read right", lambda c: "✓" if c["report_scores_right"] else "✗")
        line("Form fields found (5)", lambda c: "✓" if c["form_fields_found"] else "✗")
        if A and "newsletter_items" in A[0]["checks"]:
            line("Newsletter: retake Dec 3 + science fair Dec 11", lambda c: pct(len(c["newsletter_items"]), 2))
            line("Newsletter: right child + PTA Dec 8 6:30 pm", lambda c: ("✓" if c["newsletter_child"] else "✗") + (" ✓" if c["newsletter_pta"] else " ✗"))
        line("Message naming no child → \"whose paper?\"", lambda c: "✓" if c["asks_whose_paper"] else "✗")
        line("Deadline already past → late note offered", lambda c: "✓" if c["late_note_offered"] else "✗")
        line("Times the local AI did not answer and the paper was tried again", lambda c: str(c["ai_outages"]))
        line("Seconds for all 12 papers", lambda c: "")
        L[-1] = "| Seconds for all 12 papers | " + " | ".join(str(r["seconds"]) for r in A) + " |"
    if not B:
        name = "family_summary_photos.md" if a.photos else "family_summary_a.md"
        (out / name).write_text(chr(10).join(L) + chr(10), encoding="utf-8")
        print(chr(10).join(L))
        return
    n = len(B)
    sl = {k: sum(r["score_locked"][k] for r in B) for k in ("terms", "neg", "nums")}
    sp = {k: sum(r["score_plain"][k] for r in B) for k in ("terms", "neg", "nums")}
    nt = sum(1 for r in B if r["terms"])
    L += ["", f"## B. Parent notes → English ({n} notes in Spanish, Portuguese, Vietnamese, Chinese)", "",
          "| | FamilyDesk (locked + checked) | Same model, plain translation |", "|---|---|---|",
          f"| Safety words and weekdays right (allergies, asthma, inhaler, days of the week; {nt} notes) | {pct(sum(r['score_locked']['terms'] for r in B if r['terms']), nt)} | {pct(sum(r['score_plain']['terms'] for r in B if r['terms']), nt)} |",
          f"| \"No / not\" kept | {pct(sl['neg'], n)} | {pct(sp['neg'], n)} |",
          f"| Numbers kept | {pct(sl['nums'], n)} | {pct(sp['nums'], n)} |",
          f"| All checks passed (else the parent is warned) | {pct(sum(r['checks_pass'] for r in B), n)} | (no checks) |", "",
          "Deliberately broken English (to test the checks): " + ", ".join(f"{k} {pct(v[0], v[1])} caught" for k, v in caught.items()), ""]
    L += ["<details><summary>Every note</summary>", "", "| Lang | Parent wrote | FamilyDesk | Plain |", "|---|---|---|---|"]
    L += [f"| {r['lang']} | {r['text']} | {r['locked']} | {r['plain']} |" for r in B]
    L += ["", "</details>", ""]
    (out / "family_summary.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
