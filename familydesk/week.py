"""Turn every stored to-do and event into one family plan: duplicates merged, changed dates spotted
(old and new sentence side by side), clashes found, money added up, replies suggested."""
import re
from datetime import date, timedelta

from . import db
from . import understand as U

STOP = set("the a an and or to of for by on in at your you our is are be will this that with please from".split())
CORRECTION = U.CORRECTION


def words(s):
    return {w for w in re.findall(r"[a-z]+", (s or "").lower()) if w not in STOP and len(w) > 2}


def similar(a, b):
    wa, wb = words(a["task"] + " " + (a["sentence"] or "")), words(b["task"] + " " + (b["sentence"] or ""))
    return len(wa & wb) / max(1, min(len(wa), len(wb)))


def same_child(a, b):
    return a["child"] == b["child"] or "ALL" in (a["child"], b["child"])


def build(c, today):
    fam = db.get_family(c)
    docs = {d["id"]: d for d in db.rows(c, "SELECT * FROM docs ORDER BY id")}
    items = db.rows(c, "SELECT * FROM items ORDER BY id")
    for it in items:
        it["doc_date"] = docs[it["doc_id"]]["letter_date"] or ""
        it["sources"] = [it["doc_id"]]
        it["title"] = U.title_key(it["kind"], it["task"], it["sentence"])
    todos = [i for i in items if i["kind"] in ("todo", "payment") and i["state"] != "dismissed"]

    # 1) changed dates: a newer paper that says "correction / moved / new deadline" about the same thing
    changes = []
    for new in todos:
        if not CORRECTION.search(new["sentence"] or "") and not CORRECTION.search(docs[new["doc_id"]]["transcript"] or ""):
            continue
        for old in todos:
            if old is new or old["doc_id"] == new["doc_id"] or not same_child(old, new) or old.get("superseded_by"):
                continue
            if old["deadline"] and new["deadline"] and old["deadline"] != new["deadline"] \
                    and old["doc_date"] <= new["doc_date"] and similar(old, new) >= 0.3:
                old["superseded_by"] = new["id"]
                new["amount"] = new["amount"] or old["amount"]
                if (new.get("data") or {}).get("from_rule") == "correction":
                    new["task"], new["title"] = old["task"], old["title"]  # same errand, new date
                changes.append({"old": old["id"], "new": new["id"], "child": new["child"], "task": old["task"],
                                "old_date": old["deadline"], "new_date": new["deadline"],
                                "old_sentence": old["sentence"], "new_sentence": new["sentence"],
                                "old_doc": old["doc_id"], "new_doc": new["doc_id"]})

    # 2) duplicates: same child, same date, same errand from two papers -> one line with two sources
    live = [i for i in todos if not i.get("superseded_by")]
    for i, a in enumerate(live):
        if a.get("dup_of"):
            continue
        for b in live[i + 1:]:
            if b["doc_id"] in a["sources"] or (a["amount"] and b["amount"] and a["amount"] != b["amount"]):
                continue  # two lines of one paper, or two different amounts, are two errands
            if not b.get("dup_of") and same_child(a, b) and a["deadline"] == b["deadline"] and similar(a, b) >= 0.4:
                b["dup_of"] = a["id"]
                a["sources"].append(b["doc_id"])
                a["amount"] = a["amount"] or b["amount"]
    plan = [i for i in live if not i.get("dup_of")]

    # 3) status against today
    t = today.isoformat()
    answered = {r["doc_id"] for r in db.rows(c, "SELECT doc_id, state FROM replies") if r["state"] in ("sent", "answered")}
    for i in plan:  # only a required errand nobody has answered can be late: an optional science fair is not
        i["overdue"] = bool(i["deadline"] and i["deadline"] < t and i["state"] == "open" and i["required"]
                            and not answered & set(i["sources"]))

    # 4) events and clashes (a conference time the parent can pick vs another child's concert)
    evs = [i for i in items if i["kind"] in ("event", "closure")]
    all_day = {}
    for e in evs:  # the same trip day on two papers is one day on the calendar
        if e["kind"] == "event" and not e["time"]:
            all_day.setdefault((e["child"], e["deadline"], e["title"]), e["id"])
    evs = [e for e in evs if e["kind"] != "event" or e["time"] or e["id"] in all_day.values()]
    timed = [e for e in evs if e["time"]]
    asks = []  # "Is Daniel in the band?" - only the parent knows whether an early arrival time applies
    for e in timed:
        arr = (e.get("data") or {}).get("arrive")
        e["busy_from"], e["maybe_from"] = e["time"], None
        if not arr:
            continue
        answer, unanswered = _in_group(fam, e["child"], arr["group"])
        if answer is None:
            e["maybe_from"] = arr["time"]
            asks.append({"event": e["id"], "doc_id": e["doc_id"], "group": arr["group"], "children": unanswered,
                         "arrive": arr["time"], "sentence": arr["sentence"]})
        elif answer:
            e["busy_from"] = arr["time"]
    options = []
    for d in docs.values():
        ex = d.get("extras") or {}
        for group in ex.get("choices", []):
            tms = [(g, U.times_in(g["text"])) for g in group]
            if all(t_ for _, t_ in tms):
                day = _option_date(d, group[0]["span"][0], today)
                for g, t_ in tms:
                    options.append({"doc": d["id"], "child": d["child"], "date": day, "time": t_[0][0], "text": g["text"]})
    for o in options:
        same_day = [e for e in timed if e["deadline"] == o["date"] and e["doc_id"] != o["doc"]]
        o["clash"] = [e["id"] for e in same_day if _clash(o["time"], 30, e, e["busy_from"])]
        o["maybe"] = [e["id"] for e in same_day if e["maybe_from"] and e["id"] not in o["clash"]
                      and _clash(o["time"], 30, e, e["maybe_from"])]
    closures = {e["deadline"] for e in evs if e["kind"] == "closure"}
    replies = db.rows(c, "SELECT * FROM replies ORDER BY id DESC")
    sent_keys = {(r["kind"], r["doc_id"]) for r in replies if r["state"] in ("sent", "answered")}
    clashes = _clash_cards(options, timed, sent_keys)

    # 5) the week ahead
    end = (today + timedelta(days=14)).isoformat()  # "coming up": the next two weeks
    soon = (today + timedelta(days=14)).isoformat()
    week_todos = [i for i in plan if i["state"] == "open" and i["deadline"] and t <= i["deadline"] <= end]
    money_all = [i for i in plan if i["state"] == "open" and i["amount"] and i["deadline"] and t <= i["deadline"] <= soon]
    money = [i for i in money_all if i["required"]]            # "to pay" = required payments only
    money_opt = [i for i in money_all if not i["required"]]    # e.g. "$15 if your child missed picture day"

    # 6) replies the family probably needs to send
    suggestions = suggest(fam, docs, plan, evs, options, today)
    for s in suggestions:
        s["done"] = (s["kind"], s["doc_id"]) in sent_keys

    return {
        "today": t, "family": fam, "docs": list(docs.values()), "items": items, "plan": plan, "events": evs,
        "options": options, "changes": changes, "clashes": clashes, "asks": asks, "closures": sorted(closures),
        "waiting": waiting(replies, closures, today),
        "replies": replies, "suggestions": suggestions,
        "brief": {"todo": len(week_todos), "money": round(sum(i["amount"] for i in money), 2),
                  "money_items": [i["id"] for i in money],
                  "money_optional": round(sum(i["amount"] for i in money_opt), 2), "changes": len(changes), "conflicts": len(clashes),
                  "replies": sum(1 for s in suggestions if not s["done"]), "waiting": len(waiting(replies, closures, today)),
                  "overdue": sum(1 for i in plan if i["overdue"]),
                  "needs_child": [d["id"] for d in docs.values() if not d["error"] and not d["child"]],
                  "unread": [d["id"] for d in docs.values() if d["error"]]},
    }


def _option_date(d, before, today):
    """The day the choices are for: the last date before the tick boxes whose sentence is not a 'return by' line."""
    from noticelens.verify import find_dates, sentence_around
    tr = d["transcript"] or ""
    best = None
    for x, a, b in find_dates(tr[:before], today):
        sa, sb = U.full_sentence(tr, a, b)
        if x >= today and not re.search(r"\b(by|before|due|return|deadline)\b", tr[sa:sb], re.I):
            best = x
    return best.isoformat() if best else None


def _mins(hhmm):
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


EVENT_MINS = 60  # papers rarely say when an event ends
FOLLOW_UP_AFTER = 3  # school days without an answer


def _clash(option_time, option_mins, event, busy_from):
    """An option clashes when it overlaps [arrival or start, start + EVENT_MINS)."""
    a = _mins(option_time)
    return a < _mins(event["time"]) + EVENT_MINS and _mins(busy_from) < a + option_mins


def _in_group(fam, child, group):
    """Does the early arrival apply? (True / False / None = ask the parent, [children to ask about])."""
    if group is None:
        return True, []
    kids = [k for k in fam["children"] if child in (k["name"], "ALL")]
    answers = {k["name"]: (k.get("activities") or {}).get(group) for k in kids}
    if any(answers.values()):
        return True, []
    unanswered = [n for n, v in answers.items() if v is None]
    return (None if unanswered else False), unanswered


def _clash_cards(options, timed, sent_keys):
    """One entry per card on the page, so the number on the home page is the number of cards."""
    cards = {}
    for o in options:
        for e in o["clash"]:
            k = (o["doc"], e)
            cards.setdefault(k, {"type": "options", "doc": o["doc"], "child": o["child"], "date": o["date"], "event": e, "times": []})
            cards[k]["times"].append(o["text"])
    out = []
    for (doc, e), card in cards.items():
        if ("conference", doc) in sent_keys:
            continue  # the parent has written to the school about it
        mine = [o for o in options if o["doc"] == doc]
        card["free"] = [{"time": o["time"], "text": o["text"]} for o in mine if not o["clash"] and not o["maybe"]]
        card["maybe"] = [{"time": o["time"], "text": o["text"]} for o in mine if not o["clash"] and o["maybe"]]
        out.append(card)
    for i, a in enumerate(timed):
        for b in timed[i + 1:]:
            if a["deadline"] == b["deadline"] and a["child"] != b["child"] and a["doc_id"] != b["doc_id"] \
                    and _mins(a["busy_from"]) < _mins(b["time"]) + EVENT_MINS and _mins(b["busy_from"]) < _mins(a["time"]) + EVENT_MINS:
                out.append({"type": "events", "date": a["deadline"], "events": [a["id"], b["id"]]})
    return out


def asks_something(kind, answers):
    """Does this letter need an answer from the school? A pickup note does not; a request does."""
    return kind in ("conference", "interpreter", "fee_help", "question") or (kind == "form" and (answers or {}).get("pay") == "need_help")


def waiting(replies, closures, today):
    """Every sent request the school has not answered yet, how long it has waited, and its one follow-up letter."""
    out, seen = [], set()
    for r in replies:  # newest first: writing again replaces the older request
        k = (r["kind"], r["doc_id"])
        if r["kind"] == "followup" or r["state"] not in ("sent", "answered") or not r["sent_on"] or k in seen:
            continue
        seen.add(k)
        if r["state"] == "answered" or not asks_something(r["kind"], r["answers"]):
            continue
        sent = date.fromisoformat(r["sent_on"])
        days = [sent + timedelta(days=n + 1) for n in range(max(0, (today - sent).days))]
        school = [d for d in days if d.weekday() < 5 and d.isoformat() not in closures]
        fu = next((f for f in replies if f["followup_of"] == r["id"] and f["state"] == "sent"), None)
        out.append({"reply_id": r["id"], "kind": r["kind"], "doc_id": r["doc_id"], "child": r["child"], "sent_on": r["sent_on"],
                    "days": len(days), "school_days": len(school), "none_fit": (r["answers"] or {}).get("time") == "none",
                    "followup_sent_on": fu["sent_on"] if fu else None,
                    "followup_ready": not fu and len(school) >= FOLLOW_UP_AFTER})
    return sorted(out, key=lambda w: w["sent_on"])


def suggest(fam, docs, plan, evs, options, today):
    out = []
    lang = fam.get("language", "en")
    for d in docs.values():
        if d["error"] or not d["child"]:
            continue
        ex = d.get("extras") or {}
        if d["kind"] == "form" and (ex.get("fields") or ex.get("choices")):
            has_times = any(o["doc"] == d["id"] for o in options)
            out.append({"kind": "conference" if has_times else "form", "doc_id": d["id"], "child": d["child"]})
        if ex.get("interpreter_offer") and lang != "en" and not any(o["doc"] == d["id"] for o in options):
            out.append({"kind": "interpreter", "doc_id": d["id"], "child": d["child"]})
        if ex.get("fee_help"):
            out.append({"kind": "fee_help", "doc_id": d["id"], "child": d["child"]})
        if d["kind"] == "report_card":
            out.append({"kind": "question", "doc_id": d["id"], "child": d["child"]})
    for e in evs:
        if e["kind"] == "event" and e["time"] and U.weekday_school_hours(e["deadline"], e["time"]) \
                and re.search(r"\b(visit|appointment|clinic|doctor|dentist)\b", e["sentence"] or "", re.I):
            out.append({"kind": "early_pickup", "doc_id": e["doc_id"], "child": e["child"], "item_id": e["id"]})
    for i in plan:
        if i.get("overdue"):
            out.append({"kind": "late", "doc_id": i["doc_id"], "child": i["child"], "item_id": i["id"]})
    seen, uniq = set(), []
    for s in out:
        k = (s["kind"], s["doc_id"])
        if k not in seen:
            seen.add(k); uniq.append(s)
    return uniq
