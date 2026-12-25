"""Answer the school in the parent's language, send it in English.

How a reply is made:
  1. FamilyDesk asks a few tap-to-answer questions built from the paper (which time, may attend or not, how to pay).
  2. The English letter is assembled from templates. Every key fact (yes/no, child, date, time, amount) is filled in by
     code from the parent's taps and the family profile; the AI never writes those.
  3. Only the parent's own free-text sentence is translated by the AI, with numbers locked as placeholders.
     Two checks: the numbers must match, and a "no / not" in one language must have one in the other.
  4. The finished English letter is translated back into the parent's language (facts locked again) so the parent can
     confirm it says what they meant before sending.
"""
import re
from datetime import date

from noticelens import explain
from noticelens.verify import money

from . import understand as U

NEG = {
    "en": r"\b(not|no|never|without|none|nobody|nothing|cannot|can't|won't|don't|doesn't|isn't|aren't|n't)\b",
    "es": r"\b(no|nunca|ni|tampoco|sin|nada|nadie|jamás)\b",
    "pt": r"\b(não|nunca|nem|sem|nada|ninguém|jamais)\b",
    "vi": r"\b(không|chưa|chẳng|đừng|chả)\b",
    "zh": r"(不|没|別|别|无|無|未|勿)",
}
# Safety words are never left to the model: "maní" was once translated as "manioc" (cassava) instead of "peanut".
GLOSSARY = {
    "peanuts": {"es": ["maní", "mani", "cacahuate", "cacahuates", "cacahuete"], "pt": ["amendoim", "amendoins"],
                "vi": ["đậu phộng", "lạc"], "zh": ["花生"]},
    "tree nuts": {"es": ["nueces", "nuez"], "pt": ["nozes", "castanhas"], "vi": ["hạt cây", "các loại hạt"], "zh": ["坚果", "堅果"]},
    "milk": {"es": ["leche", "lácteos"], "pt": ["leite", "laticínios"], "vi": ["sữa"], "zh": ["牛奶", "奶"]},
    "eggs": {"es": ["huevo", "huevos"], "pt": ["ovo", "ovos"], "vi": ["trứng"], "zh": ["鸡蛋", "雞蛋", "蛋"]},
    "wheat": {"es": ["trigo", "gluten"], "pt": ["trigo", "glúten"], "vi": ["lúa mì"], "zh": ["小麦", "麸质"]},
    "shellfish": {"es": ["mariscos"], "pt": ["frutos do mar", "mariscos"], "vi": ["hải sản có vỏ", "tôm cua"], "zh": ["贝类", "海鲜"]},
    "fish": {"es": ["pescado"], "pt": ["peixe"], "vi": ["cá"], "zh": ["鱼", "魚"]},
    "soy": {"es": ["soya", "soja"], "pt": ["soja"], "vi": ["đậu nành"], "zh": ["大豆", "黄豆"]},
    "asthma": {"es": ["asma"], "pt": ["asma"], "vi": ["hen suyễn", "hen"], "zh": ["哮喘"]},
    "inhaler": {"es": ["inhalador"], "pt": ["inalador", "bombinha"], "vi": ["ống hít"], "zh": ["吸入器"]},
    "EpiPen": {"es": ["epipen", "autoinyector"], "pt": ["epipen", "caneta de adrenalina"], "vi": ["bút tiêm epinephrine"], "zh": ["肾上腺素笔"]},
    "diabetes": {"es": ["diabetes"], "pt": ["diabetes"], "vi": ["tiểu đường"], "zh": ["糖尿病"]},
    "insulin": {"es": ["insulina"], "pt": ["insulina"], "vi": ["insulin"], "zh": ["胰岛素"]},
    "seizures": {"es": ["convulsiones", "epilepsia"], "pt": ["convulsões", "epilepsia"], "vi": ["co giật", "động kinh"], "zh": ["癫痫", "抽搐"]},
    "medicine": {"es": ["medicina", "medicamento"], "pt": ["remédio", "medicamento"], "vi": ["thuốc"], "zh": ["药", "藥"]},
    # Weekdays: the model turned Portuguese "quinta-feira" (Thursday) into "Friday" and Vietnamese "thứ Ba" (Tuesday)
    # into "Wednesday" — both languages count weekdays by number. A wrong day sends a parent on the wrong day.
    "Monday": {"es": ["lunes"], "pt": ["segunda-feira", "segunda"], "vi": ["thứ hai"], "zh": ["星期一", "周一", "礼拜一"]},
    "Tuesday": {"es": ["martes"], "pt": ["terça-feira", "terça"], "vi": ["thứ ba"], "zh": ["星期二", "周二", "礼拜二"]},
    "Wednesday": {"es": ["miércoles"], "pt": ["quarta-feira", "quarta"], "vi": ["thứ tư"], "zh": ["星期三", "周三", "礼拜三"]},
    "Thursday": {"es": ["jueves"], "pt": ["quinta-feira", "quinta"], "vi": ["thứ năm"], "zh": ["星期四", "周四", "礼拜四"]},
    "Friday": {"es": ["viernes"], "pt": ["sexta-feira", "sexta"], "vi": ["thứ sáu"], "zh": ["星期五", "周五", "礼拜五"]},
    "Saturday": {"es": ["sábado"], "pt": ["sábado"], "vi": ["thứ bảy"], "zh": ["星期六", "周六", "礼拜六"]},
    "Sunday": {"es": ["domingo"], "pt": ["domingo"], "vi": ["chủ nhật"], "zh": ["星期日", "星期天", "周日", "礼拜天"]},
}


def lock_terms(text, lang):
    """Replace safety words with [[TERM1]]... placeholders; returns (text, {token: ("text", english)})."""
    facts, n = {}, 0
    pairs = sorted(((w, en) for en, by in GLOSSARY.items() for w in by.get(lang, [])), key=lambda p: -len(p[0]))
    for w, en in pairs:
        pat = re.escape(w) if lang == "zh" else rf"(?<!\w){re.escape(w)}(?!\w)"
        def sub(m):
            nonlocal n
            n += 1
            facts[f"TERM{n}"] = ("text", en)
            return f"[[TERM{n}]]"
        text = re.sub(pat, sub, text, flags=re.I)
    return text, facts


def lock_terms_en(text, lang, start=0):
    """English safety words -> placeholders that will be filled with the parent's own word from the glossary."""
    facts, n = {}, start
    for en in sorted(GLOSSARY, key=len, reverse=True):
        words = GLOSSARY[en].get(lang)
        if not words:
            continue
        def sub(m):
            nonlocal n
            n += 1
            facts[f"TERM{n}"] = ("text", words[0])
            return f"[[TERM{n}]]"
        text = re.sub(rf"(?<!\w){re.escape(en)}(?!\w)", sub, text, flags=re.I)
    return text, facts


LANG_NAME = {"es": "Spanish", "zh": "Chinese", "vi": "Vietnamese", "pt": "Portuguese", "en": "English"}


def _d(iso):
    d = date.fromisoformat(iso)
    return f"{d:%A}, {d:%B} {d.day}"


def _t(hhmm):
    h, m = map(int, hhmm.split(":"))
    return f"{(h - 1) % 12 + 1}:{m:02d} {'am' if h < 12 else 'pm'}"


def child_of(fam, name):
    return next((c for c in fam["children"] if c["name"] == name), None)


def questions(kind, doc, state, fam):
    """Tap-to-answer questions for one suggested reply. Labels are keys the page translates."""
    ex = doc.get("extras") or {}
    child = child_of(fam, doc["child"]) or {}
    qs = []
    if kind == "conference":
        opts = [o for o in state["options"] if o["doc"] == doc["id"]]
        free = [o for o in opts if not o["clash"]]
        qs.append({"id": "time", "type": "choice", "label": "q_pick_time",
                   "options": [{"value": o["time"], "text": o["text"], "date": o["date"],
                                "clash": [_clash_name(state, e) for e in o["clash"]],
                                "recommended": bool(free) and o is free[0]} for o in opts]})
        qs.append({"id": "interpreter", "type": "yesno", "label": "q_need_interpreter",
                   "default": fam["language"] != "en"})
    if kind == "form":
        for gi, group in enumerate(ex.get("choices", [])):
            qs.append({"id": f"choice{gi}", "type": "choice", "label": "q_choose_one",
                       "options": [{"value": g["text"], "text": g["text"]} for g in group]})
        qs.append({"id": "fields", "type": "fields", "label": "q_check_fields",
                   "fields": U.prefill(ex.get("fields", []), fam, child)})
        amt = _doc_amount(state, doc)
        if amt:
            qs.append({"id": "pay", "type": "choice", "label": "q_how_pay", "amount": amt,
                       "options": [{"value": v, "text": v} for v in ("cash", "check", "online", "need_help")]})
    if kind == "interpreter":
        ev = _doc_event(state, doc)
        qs.append({"id": "language", "type": "text", "label": "q_language", "default": LANG_NAME[fam["language"]]})
        if ev:
            qs.append({"id": "meeting", "type": "info", "label": "q_meeting", "value": f"{_d(ev['deadline'])} {_t(ev['time'])}" if ev["time"] else _d(ev["deadline"])})
    if kind == "early_pickup":
        ev = _doc_event(state, doc)
        qs.append({"id": "who", "type": "text", "label": "q_who_picks_up", "default": fam["parent"]})
        qs.append({"id": "when", "type": "info", "label": "q_pickup_time",
                   "value": f"{_d(ev['deadline'])}, {_t(_minus(ev['time'], 30))}" if ev else ""})
    if kind == "fee_help":
        qs.append({"id": "help", "type": "choice", "label": "q_fee_help",
                   "options": [{"value": v, "text": v} for v in ("meal_application", "payment_plan")]})
    if kind == "question":
        rep = ex.get("report") or {}
        qs.append({"id": "ask", "type": "multi", "label": "q_questions",
                   "options": [{"value": q, "text": q} for q in rep.get("questions", [])]})
    if kind == "late":
        qs.append({"id": "when", "type": "choice", "label": "q_late_when",
                   "options": [{"value": v, "text": v} for v in ("tomorrow", "this_week")]})
    qs.append({"id": "note", "type": "free", "label": "q_note"})
    return qs


def _clash_name(state, item_id):
    e = next(i for i in state["items"] if i["id"] == item_id)
    return {"child": e["child"], "title": e["task"], "time": e["time"]}


def _doc_amount(state, doc):
    amts = [i["amount"] for i in state["plan"] if i["doc_id"] == doc["id"] and i["amount"]]
    if not amts:
        amts = [m["amount"] for m in U.money_items(doc["transcript"] or "")]
    return max(amts) if amts else None


def _doc_event(state, doc):
    evs = [i for i in state["items"] if i["doc_id"] == doc["id"] and i["time"]]
    return evs[0] if evs else None


def _minus(hhmm, mins):
    h, m = map(int, hhmm.split(":"))
    t = h * 60 + m - mins
    return f"{t // 60:02d}:{t % 60:02d}"


def compose(kind, answers, doc, state, fam, generate):
    child = child_of(fam, doc["child"]) or {"name": doc["child"], "grade": "", "teacher": "", "school": ""}
    first = child["name"].split()[0]
    teacher = child.get("teacher") or "Teacher"
    lines, guide = [f"Dear {teacher},", ""], None
    if kind == "conference":
        opt = answers.get("time")
        o = next((o for o in state["options"] if o["doc"] == doc["id"] and o["time"] == opt), None)
        if not o:
            raise ValueError("pick a time")
        lines.append(f"I would like the parent-teacher conference for {child['name']} (Grade {child['grade']}) "
                     f"on {_d(o['date'])} at {_t(o['time'])}.")
        if answers.get("interpreter"):
            lines.append(f"I would like a {LANG_NAME[fam['language']]} interpreter at the conference, please.")
    elif kind == "form":
        picks = [answers[k] for k in sorted(answers) if k.startswith("choice")]
        guide = [{"label": f["label"], "value": f.get("value"), "source": f.get("source")} for f in answers.get("fields", [])]
        guide += [{"label": "Tick", "value": p, "source": "parent_choice"} for p in picks]
        lines.append(f"I am returning the form for {child['name']} (Grade {child['grade']}).")
        for p in picks:
            lines.append(f"My answer: {p[0].upper() + p[1:].lower() if p.isupper() is False else p}")
        pay, amt = answers.get("pay"), _doc_amount(state, doc)
        if pay and amt:
            lines.append({"cash": f"I am sending ${amt:,.2f} in cash.", "check": f"I am sending a check for ${amt:,.2f}.",
                          "online": f"I will pay ${amt:,.2f} online.",
                          "need_help": f"Paying ${amt:,.2f} is hard for our family right now. Is there financial help?"}[pay])
    elif kind == "interpreter":
        ev = _doc_event(state, doc)
        when = f" on {_d(ev['deadline'])}" + (f" at {_t(ev['time'])}" if ev and ev["time"] else "") if ev else ""
        lines.append(f"I am the parent of {child['name']}. I would like a {answers.get('language') or LANG_NAME[fam['language']]} "
                     f"interpreter for the meeting{when}.")
        lines.append("I understand that this is provided at no cost. Thank you for arranging it.")
    elif kind == "early_pickup":
        ev = _doc_event(state, doc)
        lines.append(f"{child['name']} has a medical appointment on {_d(ev['deadline'])} at {_t(ev['time'])}. "
                     f"{answers.get('who') or fam['parent']} will pick {first} up at {_t(_minus(ev['time'], 30))}.")
    elif kind == "fee_help":
        lines.append({"meal_application": f"Could you please send me the free and reduced-price meal application for {child['name']}?",
                      "payment_plan": f"Could we pay {child['name']}'s balance in smaller payments?"}[answers.get("help") or "meal_application"])
    elif kind == "question":
        lines.append(f"Thank you for {first}'s report. I have some questions:")
        for q in answers.get("ask", []):
            lines.append(f"- {q}")
    elif kind == "late":
        item = next((i for i in state["plan"] if i["doc_id"] == doc["id"]), None)
        lines.append(f"I am sorry that \"{item['task'] if item else 'the form'}\" for {child['name']} is late. "
                     f"I will bring it {'tomorrow' if answers.get('when') == 'tomorrow' else 'this week'}.")
    note_check = None
    if (answers.get("note") or "").strip():
        en, note_check = translate_note(answers["note"].strip(), fam["language"], generate)
        if en:
            lines.append(en)
    lines += ["", "Thank you,", f"{fam['parent']}, parent of {child['name']}", fam.get("phone", "")]
    english = "\n".join(lines).strip()
    back, back_ok = back_translate(english, fam["language"], generate)
    checks = [{"name": "facts_from_code", "ok": True}]
    if note_check:
        checks += note_check
    checks.append({"name": "back_translation", "ok": back_ok})
    return {"english": english, "back": back, "checks": checks, "guide": guide,
            "ok": all(c["ok"] for c in checks)}


def negation(text, lang):
    return bool(re.search(NEG.get(lang, NEG["en"]), (text or "").lower()))


def numbers(text):
    return sorted(re.findall(r"\d+(?:[.:]\d+)?", text or ""))


def is_english(out, src):
    plain = explain.TOKEN.sub("", out)
    letters = re.findall(r"[^\W\d_]", plain)
    if not letters or plain.strip() == explain.TOKEN.sub("", src).strip():
        return False
    return sum(c.isascii() for c in letters) / len(letters) > 0.9


def translate_note(text, lang, generate):
    """Parent's own sentence -> English, numbers locked, then two checks."""
    if lang == "en":
        return text, [{"name": "note_numbers", "ok": True}, {"name": "note_negation", "ok": True}]
    masked, facts = explain.mask(text, date.today())
    masked, terms = lock_terms(masked, lang)
    facts.update(terms)
    prompt = (f"Translate this message from a parent, written in {LANG_NAME[lang]}, into polite, simple English. "
              "Keep every [[...]] placeholder exactly as written. Reply with only the English.\n\n"
              f"{LANG_NAME[lang]}: {masked}\nEnglish:")
    en = None
    for temp in (0.0, 0.5):
        out = (generate(prompt, temp) or "").strip().strip('"').split("\n")[0].strip()
        ok, _ = explain.validate(out, facts)
        if ok and not is_english(out, masked):
            ok = False  # the model handed the original back (seen with Chinese notes)
        if ok:
            en = explain.TOKEN.sub(lambda m: facts[m.group(1)][1] if facts[m.group(1)][0] == "text"
                                   else facts[m.group(1)][1].isoformat(), out)
            break
    if en is None:
        return None, [{"name": "note_numbers", "ok": False, "why": "translation changed a number"}]
    return en, [{"name": "note_numbers", "ok": numbers(en) == numbers(text)},
                {"name": "note_safety_words", "locked": [v[1] for k, v in facts.items() if k.startswith("TERM")],
                 "ok": all(v[1].lower() in en.lower() for k, v in facts.items() if k.startswith("TERM"))},
                {"name": "note_negation", "ok": negation(text, lang) == negation(en, "en"),
                 "why": None if negation(text, lang) == negation(en, "en") else "a 'no / not' appears in only one version"}]


def back_translate(english, lang, generate):
    if lang == "en":
        return english, True
    out_lines, ok_all = [], True
    lines = english.split("\n")
    for i, line in enumerate(lines):
        s = line.strip()
        # greeting, closing and signature stay as written (names do not translate); only the body is translated
        if not s or i == 0 or s.startswith("Thank you,") or i >= len(lines) - 2 or re.fullmatch(r"[\d()+\- .]+", s):
            out_lines.append(line)
            continue
        masked, facts = explain.mask(line, date.today())
        masked, terms = lock_terms_en(masked, lang)
        facts.update(terms)
        tr, why = explain.translate_locked(masked, facts, lang, generate)
        if tr is None:
            ok_all = False
            out_lines.append("⚠ " + line)
        else:
            out_lines.append(tr)
    return "\n".join(out_lines), ok_all
