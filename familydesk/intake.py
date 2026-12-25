"""Bring one piece of paperwork in: read it, decide what it is and whose it is, store its to-dos and events."""
import json
from datetime import datetime

from noticelens import pipeline
from noticelens.relative import letter_date

from . import understand as U


def ingest(c, family, payload, today, source="photo", filename=None, child_override=None):
    res = pipeline.analyze(payload, today=today) if source == "photo" else pipeline.analyze_text(payload, today=today)
    now = datetime.now().isoformat(timespec="seconds")
    if not res.get("ok"):
        cur = c.execute("INSERT INTO docs (received, source, filename, error, analysis) VALUES (?,?,?,?,?)",
                        (now, source, filename, res.get("error"), json.dumps(res)))
        c.commit()
        return {"doc_id": cur.lastrowid, **res}
    tr = res["transcript"]
    kind, kind_info = U.classify(tr, pipeline.ask_json)
    child, child_info = (child_override, {"how": "parent"}) if child_override else U.assign_child(tr, family)
    fields, choices = U.form_parts(tr)
    extras = {
        "events": U.events(tr, today, kind),
        "fields": fields, "choices": choices,
        "report": U.report_card(tr) if kind == "report_card" else None,
        "fee_help": U.fee_help(tr), "interpreter_offer": U.interpreter_offer(tr),
        "corrections": U.corrections(tr, today),
        "other_dates": res.get("other_dates", []), "rejected": res.get("rejected", []),
    }
    if extras["report"]:
        extras["report"]["questions"] = U.report_questions(extras["report"], pipeline.ask_json)
    cur = c.execute(
        "INSERT INTO docs (received, source, filename, kind, kind_info, child, child_info, letter_date, transcript, analysis, extras)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (now, source, filename, kind, json.dumps(kind_info), child, json.dumps(child_info), U.doc_date(tr, today), tr,
         json.dumps({k: res[k] for k in ("model", "seconds", "sharpness", "model_status") if k in res}), json.dumps(extras)))
    doc_id = cur.lastrowid
    cor_spans = [(tuple(k["span"]), k["old_dates"]) for k in extras["corrections"]]
    for it in res["items"]:
        if it.get("span") and any(a <= it["span"][0] < b and it.get("deadline") in old for (a, b), old in cor_spans):
            continue  # "the earlier letter said December 1": the date being replaced is not a to-do
        amount = None
        if it.get("amount"):
            from noticelens.verify import money
            amount = money(it["amount"])
        sent = it.get("sentence") or it.get("quote") or ""
        tms = U.times_in(sent)
        c.execute("INSERT INTO items (doc_id, child, kind, task, deadline, time, amount, required, condition, label, how,"
                  " sentence, data) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (doc_id, child, "payment" if amount else "todo", it["task"], it.get("deadline"),
                   tms[0][0] if tms else None, amount, int(bool(it.get("required"))), it.get("condition"),
                   it["status"], it.get("how"), sent,
                   json.dumps({k: it.get(k) for k in ("span", "date_span", "amount_span", "anchor_span", "anchor_date", "sentence_span",
                                                         "model_said", "reason")})))
    have = {(r["deadline"], r["time"]) for r in c.execute("SELECT deadline, time FROM items WHERE doc_id = ?", (doc_id,))}
    for cor in extras["corrections"]:  # safety net: the model may skip a correction notice entirely
        if not any(d == cor["date"] for d, _ in have):
            c.execute("INSERT INTO items (doc_id, child, kind, task, deadline, required, label, how, sentence, data)"
                      " VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (doc_id, child, "todo", "New deadline (correction)", cor["date"], 1, "checked",
                       "rule: correction notice", cor["sentence"],
                       json.dumps({"span": cor["span"], "from_rule": "correction", "old_dates": cor["old_dates"]})))
            have.add((cor["date"], None))
    # recall safety net: a dated sentence with action words ("must be returned by…") the model skipped becomes a
    # "please check" to-do, so it still reaches the calendar, the money total and the late-note logic
    letter_span = letter_date(tr, today)[1]
    ev_sents = {e["sentence"] for e in extras["events"]}
    for o in extras["other_dates"]:
        sent = " ".join(o["sentence"].split())
        if not o["maybe_todo"] or tuple(o["date_span"]) == letter_span or sent in ev_sents \
                or any(d == o["date"] for d, _ in have) or any(a <= o["date_span"][0] < b for (a, b), _ in cor_spans):
            continue
        from noticelens.verify import condition_rule, find_money
        amt = find_money(sent)
        task = _short(sent)
        if len(task.split()) < 5:  # "Please tell us by Monday…" needs the sentence before it to make sense
            prev = _prev_sentence(tr, o["span"][0])
            if prev:
                sent = prev + " " + sent
                task = _short(prev) + " — " + task.lower()
        req, cond = condition_rule(sent)  # "you have the right to an interpreter ... if you need one" is a choice
        c.execute("INSERT INTO items (doc_id, child, kind, task, deadline, amount, required, condition, label, how, sentence, data)"
                  " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (doc_id, child, "payment" if amt else "todo", U.clip(task, 120), o["date"], amt[0][0] if amt else None,
                   int(req if req is not None else True), cond, "needs_review", "rule: dated sentence with action words; the AI did not list it", sent,
                   json.dumps({"span": o["span"], "date_span": o["date_span"], "from_rule": "other_dates"})))
        have.add((o["date"], None))
    # same safety net for sentences whose date is relative ("bring the form and $15 on that day")
    for sa, sb, sent in U.sentences(tr):
        from noticelens.relative import relative_deadline
        from noticelens.pipeline import ACTION_WORDS
        from noticelens.verify import REQUIRED_WORDS, find_dates, find_money, condition_rule
        if find_dates(sent, today) or not (ACTION_WORDS.search(sent) or REQUIRED_WORDS.search(sent)):
            continue
        rel = relative_deadline(sent, tr, sa, today)
        if not rel or any(d == rel["deadline"].isoformat() for d, _ in have):
            continue
        amt = find_money(sent)
        req, cond = condition_rule(sent)
        c.execute("INSERT INTO items (doc_id, child, kind, task, deadline, amount, required, condition, label, how, sentence, data)"
                  " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (doc_id, child, "payment" if amt else "todo", _short(sent), rel["deadline"].isoformat(),
                   amt[0][0] if amt else None, int(req if req is not None else True), cond, "computed", rel["how"], sent,
                   json.dumps({"span": (sa, sb), "anchor_span": rel["anchor_span"], "anchor_date": rel["anchor_date"], "from_rule": "relative"})))
        have.add((rel["deadline"].isoformat(), None))
    for ev in extras["events"]:
        if (ev["date"], ev["time"]) in have and ev["time"]:
            continue  # already a to-do with the same date and time (e.g. "attend the meeting")
        c.execute("INSERT INTO items (doc_id, child, kind, task, deadline, time, label, sentence, data) VALUES (?,?,?,?,?,?,?,?,?)",
                  (doc_id, child, ev["kind"], _event_title(ev), ev["date"], ev["time"], "checked", ev["sentence"],
                   json.dumps({"span": ev["span"], "changed_from": ev.get("changed_from"), "is_transport": ev.get("is_transport"), "arrive": ev.get("arrive")})))
    c.commit()
    return {"doc_id": doc_id, "ok": True, "kind": kind, "child": child}


def _prev_sentence(text, start):
    prev = [s for a, b, s in U.sentences(text[:start]) if len(s.split()) > 3]
    return prev[-1] if prev else None


def _short(sentence):
    import re
    s = re.sub(r"^(Reminder|Note|Please note|Important)\s*[:,-]\s*", "", sentence.strip(), flags=re.I)
    s = re.split(r"\s+(?:by|before|no later than|on or before)\s+(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d)", s)[0]
    s = s.rstrip(" .,")
    return U.clip(s[:1].upper() + s[1:], 120)


def _event_title(ev):
    """Short calendar title from the event sentence, by rules (the full sentence is always kept alongside)."""
    import re
    s = ev["sentence"]
    if ev["kind"] == "closure":
        return "School closed"
    if ev.get("is_transport") or re.search(r"\b(bus|pickup|pick-up)\b", s, re.I):
        def ampm(hhmm):
            h, m = map(int, hhmm.split(":"))
            return f"{(h - 1) % 12 + 1}:{m:02d} {'am' if h < 12 else 'pm'}"
        return "Bus pickup time changes" + (f" (was {ampm(ev['changed_from'])})" if ev.get("changed_from") else "")
    if re.match(r"^[A-Z][\w' -]{2,40}:", s) and not re.match(r"^(Patient|Student|Date|Dear)\b", s):
        return s.split(":")[0]
    s = re.sub(r"^Dear [^,]{2,60},\s*", "", s)
    s = re.sub(r"^(Patient|Student):\s*[A-Z][a-z]+(\s[A-Z][a-z]+)?\s*", "", s)
    s = re.sub(r"^(This letter confirms|Please note that|We are pleased to confirm)\s+(an?\s+)?", "", s, flags=re.I)
    s = re.split(r"\s+(?:is scheduled for|is on|will be on|on (?:Mon|Tue|Wed|Thu|Fri|Sat|Sun))", s)[0]
    s = s.rstrip(" .,")
    return U.clip(s[:1].upper() + s[1:], 90)


def set_child(c, doc_id, child):
    c.execute("UPDATE docs SET child = ?, child_info = ? WHERE id = ?", (child, json.dumps({"how": "parent"}), doc_id))
    c.execute("UPDATE items SET child = ? WHERE doc_id = ?", (child, doc_id))
    c.commit()
