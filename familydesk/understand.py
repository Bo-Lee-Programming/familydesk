"""After the reader has a transcript and checked to-dos: what kind of paper is this, whose is it,
and what else is in it (form fields, choices, timed events, report-card scores, closures)?

Pattern everywhere: the AI proposes, rules check, the parent decides when the two disagree.
"""
import re
from datetime import date

from noticelens.relative import letter_date
from noticelens.verify import find_dates, find_money, sentence_around

KINDS = ["notice", "form", "bill", "report_card", "transport", "appointment"]
RULES = {
    "form": [r"[□☐■]", r"\[ \]", r"_{4,}", r"\bsignature\b", r"\bplease choose\b", r"\breturn this form\b"],
    "bill": [r"\bbalance\b", r"\bamount due\b", r"\bpayment due\b", r"\bstatement\b", r"\baccount\b", r"\bpay \$"],
    "report_card": [r"\breport card\b", r"\bprogress report\b", r"\bscoring key\b", r"\bstandard\b", r"\bquarter\b", r"\bgpa\b"],
    "transport": [r"\bbus\b", r"\broute\b", r"\bpick ?up\b", r"\bdrop-?off\b", r"\btransportation\b"],
    "appointment": [r"\bappointment\b", r"\bclinic\b", r"\bpatient\b", r"\breschedule\b", r"\bvisit\b"],
}


def rule_scores(text):
    t = text.lower()
    return {k: sum(bool(re.search(p, t)) for p in pats) for k, pats in RULES.items()}


def classify(transcript, ask_json):
    """AI label checked against keyword evidence. Returns (kind, info)."""
    scores = rule_scores(transcript)
    ai = ask_json(
        "What kind of school paperwork is this? Choose one: notice, form, bill, report_card, transport, appointment.\n"
        "form = the parent must fill in or tick something; bill = money owed; report_card = grades or scores; "
        "transport = bus or pickup; appointment = a booked visit; notice = anything else.\n"
        'Reply with JSON: {"kind": "...", "why": "a few words"}\n\n' + transcript[:2500]) or {}
    ai_kind = ai.get("kind") if ai.get("kind") in KINDS else None
    best = max(scores, key=scores.get)
    if ai_kind and (ai_kind == "notice" or scores.get(ai_kind, 0) >= 1):
        kind, how = ai_kind, "ai_confirmed_by_keywords" if ai_kind != "notice" else "ai"
        if ai_kind == "notice" and scores[best] >= 3:
            kind, how = best, "keywords_over_ai"
    elif ai_kind in ("form", "bill", "report_card") and scores.get(ai_kind, 0) == 0:
        # e.g. a correction letter that only *mentions* a permission slip: no tick boxes, no blanks -> not a form
        kind, how = (best, "keywords_over_ai") if scores[best] >= 2 else ("notice", "ai_overruled")
    elif scores[best] >= 2:
        kind, how = best, "keywords_over_ai" if ai_kind else "keywords"
    else:
        kind, how = ai_kind or "notice", "ai_unconfirmed" if ai_kind else "default"
    return kind, {"ai": ai_kind, "ai_why": ai.get("why"), "scores": scores, "how": how}


def assign_child(transcript, family):
    """Rules only: names, school, grade, teacher. Returns (child_name | 'ALL' | None, info)."""
    t = transcript.lower()
    scores = {}
    for ch in family["children"]:
        first, last = ch["name"].split()[0].lower(), ch["name"].split()[-1].lower()
        school_words = [w for w in re.findall(r"[a-z]+", ch["school"].lower())
                        if w not in ("school", "middle", "elementary", "high", "academy", "the")]
        s = 0
        s += 5 if ch["name"].lower() in t else 0
        s += 3 if re.search(rf"\b{re.escape(first)}\b", t) and ch["name"].lower() not in t else 0
        s += 3 if school_words and all(w in t for w in school_words) else 0
        s += 1 if re.search(rf"\bgrade {re.escape(ch['grade'])}\b", t) else 0
        teacher_last = ch.get("teacher", "").split()[-1].lower() if ch.get("teacher") else ""
        s += 2 if teacher_last and re.search(rf"\b{re.escape(teacher_last)}\b", t) else 0
        scores[ch["name"]] = s
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    district = bool(re.search(r"\ball (district )?schools\b|\bschool district\b|\bdistrict schools\b", t))
    top = ranked[0] if ranked else (None, 0)
    second = ranked[1][1] if len(ranked) > 1 else 0
    if top[1] >= 3 and top[1] > second:
        who = top[0]
    elif district and top[1] < 3:
        who = "ALL"
    elif top[1] >= 3 and top[1] == second:
        who = "ALL"
    else:
        who = None  # ask the parent
    return who, {"scores": scores, "district": district}


def full_sentence(text, a, b):
    """Sentence around [a, b), joining lines the model wrapped mid-sentence (a line ending in a word or comma)."""
    def boundary_before(i):
        j = i
        while j > 0:
            ch = text[j - 1]
            if ch in ".!?;" and (j == len(text) or text[j:j + 1] in (" ", "\n", "|")):
                return j
            if ch == "|" :
                return j
            if ch == "\n":
                prev = text[:j - 1].rstrip()
                if not prev or not re.search(r"[a-z,]$", prev):
                    return j
            j -= 1
        return 0

    def boundary_after(i):
        j = i
        while j < len(text):
            ch = text[j]
            if ch in ".!?" and (j + 1 == len(text) or text[j + 1] in " \n|"):
                return j + 1
            if ch == "|":
                return j
            if ch == "\n" and not re.search(r"[a-z,]$", text[:j].rstrip()):
                return j
            j += 1
        return len(text)
    sa, sb = boundary_before(a), boundary_after(b)
    while sa < sb and text[sa] in " \n|":
        sa += 1
    return sa, sb


TIME = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?\b", re.I)


def _hhmm(m):
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3).lower()
    if ap == "p" and h != 12:
        h += 12
    if ap == "a" and h == 12:
        h = 0
    return f"{h:02d}:{mi:02d}"


def times_in(text):
    return [(_hhmm(m), m.start(), m.end()) for m in TIME.finditer(text or "")]


def events(transcript, today, kind):
    """Dated sentences with a clock time (concert at 4:00 pm, visit at 2:30 pm, bus now 7:05 am) and closures."""
    out, seen = [], set()
    ld, _ = letter_date(transcript, today)
    for d, a, b in find_dates(transcript, today):
        sa, sb = full_sentence(transcript, a, b)
        if (sa, sb, d) in seen or d == ld:
            continue
        seen.add((sa, sb, d))
        sent = " ".join(transcript[sa:sb].split())
        low = sent.lower()
        if re.search(r"\b(closed|no school|holiday)\b", low):
            out.append({"kind": "closure", "date": d.isoformat(), "time": None, "sentence": sent, "span": (sa, sb)})
            continue
        ts = times_in(sent)
        if not ts:
            continue
        m = re.search(r"\bfrom\b.*?\bto\b", low)
        t = ts[-1][0] if (m and len(ts) >= 2) else ts[0][0]  # "moves from 7:20 am to 7:05 am" -> the new time
        changed_from = ts[0][0] if (m and len(ts) >= 2) else None
        out.append({"kind": "event", "date": d.isoformat(), "time": t, "changed_from": changed_from,
                    "sentence": sent, "span": (sa, sb), "is_transport": kind == "transport"})
    return out


FIELD = re.compile(r"^\s*(?P<label>[A-Za-z][^:_\n\d|]{1,45}?)\s*:[ \t]*(?:_{3,})?[ \t]*$", re.M)
CHOICE = re.compile(r"^\s*(?:[□☐■]|\[ ?\])\s*(?P<text>.+?)\s*$", re.M)


def form_parts(transcript):
    fields = [{"label": m.group("label").strip(), "span": (m.start("label"), m.end("label"))} for m in FIELD.finditer(transcript)]
    choices, group, last_end = [], [], -10
    for m in CHOICE.finditer(transcript):
        if group and transcript.count("\n", last_end, m.start()) > 1:
            choices.append(group); group = []
        group.append({"text": m.group("text"), "span": (m.start("text"), m.end("text"))})
        last_end = m.end()
    if group:
        choices.append(group)
    return fields, choices


PREFILL = [
    (r"student'?s? name|child'?s? name|name of student|^name$", lambda f, c: c["name"]),
    (r"\bgrade\b", lambda f, c: c["grade"]),
    (r"allerg|medical", lambda f, c: c.get("allergies") or "None"),
    (r"birth", lambda f, c: c.get("birthday", "")),
    (r"teacher", lambda f, c: c.get("teacher", "")),
    (r"phone", lambda f, c: f["phone"]),
    (r"parent.*name|guardian.*name", lambda f, c: f["parent"]),
    (r"address", lambda f, c: f.get("address", "")),
    (r"language", lambda f, c: {"es": "Spanish", "zh": "Chinese (Mandarin)", "vi": "Vietnamese",
                                "pt": "Portuguese", "en": ""}.get(f["language"], "")),
]


def prefill(fields, family, child):
    out = []
    for fd in fields:
        lab = fd["label"].lower()
        if "sign" in lab:
            out.append({**fd, "value": None, "source": "parent_signs"})
            continue
        val, src = None, "ask_parent"
        for pat, fn in PREFILL:
            if child and re.search(pat, lab):
                val, src = fn(family, child), "family_profile"
                break
        out.append({**fd, "value": val, "source": src})
    return out


SCORE_ROW = re.compile(r"^(?P<subject>[A-Za-z][A-Za-z /&]+?)\s*\|\s*(?P<score>[^|]+?)\s*\|\s*(?P<comment>.*)$", re.M)
SCORE_ROW_PLAIN = re.compile(r"^(?P<subject>[A-Z][A-Za-z /&]{2,30}?)\s+(?P<score>\d(?:\s+[a-z]+)?|[A-F][+-]?)\s+(?P<comment>.+)$", re.M)
KEY = re.compile(r"(\d)\s*=\s*([A-Za-z][A-Za-z ]+?)(?=,|\.|$)")


def report_card(transcript):
    key = {k: v.strip() for k, v in KEY.findall(transcript)}
    rows = []
    found = list(SCORE_ROW.finditer(transcript)) or list(SCORE_ROW_PLAIN.finditer(transcript))
    for m in found:
        subj, score, comment = m.group("subject").strip(), m.group("score").strip(), m.group("comment").strip()
        if subj.lower() in ("subject", "what", "scoring key", "student", "teacher comment"):
            continue
        attendance = bool(re.search(r"attendance|absence|tard", subj + " " + score, re.I))
        rows.append({"subject": subj, "score": score, "comment": comment,
                     "meaning": None if attendance else key.get(score), "attendance": attendance,
                     "span": (m.start(), m.end())})
    numeric = [r for r in rows if r["score"].isdigit() and not r["attendance"]]
    low = min(numeric, key=lambda r: int(r["score"])) if numeric else None
    teacher = re.search(r"teacher comment:\s*(.+)", transcript, re.I)
    return {"key": key, "rows": rows, "focus": low["subject"] if low and key else None,
            "teacher_comment": teacher.group(1).strip() if teacher else None}


def report_questions(card, ask_json):
    """AI suggests what a parent could ask the teacher; checked so every question names a subject on the card."""
    if not card["rows"]:
        return []
    summary = "; ".join(f"{r['subject']}: {r['score']} ({r['meaning'] or r['comment']})" for r in card["rows"])
    got = ask_json("A parent who does not read English well received this report card. Write 3 short, polite questions "
                   "the parent could ask the teacher, focused on the weakest areas. Reply JSON: {\"questions\": [\"...\"]}\n\n"
                   + summary + "\nTeacher comment: " + (card.get("teacher_comment") or "")) or {}
    subjects = [r["subject"].lower() for r in card["rows"]]
    qs = [q for q in got.get("questions", []) if isinstance(q, str) and any(s in q.lower() for s in subjects)]
    return qs[:3] or [f"What can we do at home to help with {card['focus']}?"] if card.get("focus") else qs[:3]


def money_items(transcript):
    return [{"amount": v, "span": (s, e)} for v, s, e in find_money(transcript)]


CORRECTION = re.compile(r"\b(correction|has moved|have moved|moved to|changed to|new deadline|instead of|rescheduled|now due)\b", re.I)
NEW_DATE = re.compile(r"\b(new deadline|moved to|changed to|now due|instead)\b", re.I)


def corrections(transcript, today):
    """'The earlier letter said December 1; the new deadline is Wednesday, December 2.' -> Dec 2, with context."""
    out = []
    ld, _ = letter_date(transcript, today)
    for m in CORRECTION.finditer(transcript):
        sa, sb = full_sentence(transcript, m.start(), m.end())
        # include the following sentence: corrections often name the thing first and the date second
        nb = full_sentence(transcript, min(sb + 1, len(transcript) - 1), min(sb + 2, len(transcript)))[1] if sb < len(transcript) - 2 else sb
        window = transcript[sa:nb]
        ds = [d for d in find_dates(window, today) if d[0] != ld]  # "Correction | November 19" in a title is not a deadline
        if not ds or not NEW_DATE.search(window) and len(ds) < 2:
            continue
        k = NEW_DATE.search(window)
        after = [d for d in ds if k and d[1] >= k.start()]
        new = (after[0] if after else ds[-1])[0]
        old = [d[0] for d in ds if d[0] != new]
        out.append({"date": new.isoformat(), "old_dates": [o.isoformat() for o in old],
                    "sentence": " ".join(window.split()), "span": (sa, nb)})
    uniq = {}
    for c in out:
        uniq.setdefault(c["date"], c)
    return list(uniq.values())


def doc_date(transcript, today):
    d, _ = letter_date(transcript, today)
    return d.isoformat() if d else None


def fee_help(transcript):
    return bool(re.search(r"free or reduced|reduced-price|fee waiver|financial (help|assistance)|payment plan", transcript, re.I))


def interpreter_offer(transcript):
    return bool(re.search(r"\binterpret", transcript, re.I))


def weekday_school_hours(d, t):
    return date.fromisoformat(d).weekday() < 5 and t and "08:00" <= t <= "15:00"
