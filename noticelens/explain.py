"""Home-language explanation with locked facts.

The model never sees a date, an amount or any other number. Before translation every
digit-bearing fact in the source sentence is replaced with a placeholder ([[D1]], [[A1]], [[N1]]).
The model translates the words; NoticeLens then checks that every placeholder came back exactly
once and that the model wrote no digits of its own, and only then fills the placeholders with the
verified values, formatted by code for the chosen language. If the check fails twice, the user
gets the facts (formatted by code) plus the original sentence instead of a translation.
"""
import json
import re
from datetime import date

from .pipeline import NotRecorded
from .verify import find_dates, find_money

LANGS = {
    "es": "Spanish", "zh": "Simplified Chinese", "vi": "Vietnamese", "pt": "Portuguese",
}
WEEK = {
    "es": ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"],
    "zh": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"],
    "vi": ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"],
    "pt": ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"],
}
MONTH = {
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
           "noviembre", "diciembre"],
    "pt": ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
           "novembro", "dezembro"],
}
LABELS = {
    "es": {"due": "Fecha límite", "amount": "Importe", "req": "Obligatorio", "opt": "Opcional"},
    "zh": {"due": "截止日期", "amount": "金额", "req": "必须做", "opt": "可选"},
    "vi": {"due": "Hạn chót", "amount": "Số tiền", "req": "Bắt buộc", "opt": "Không bắt buộc"},
    "pt": {"due": "Prazo", "amount": "Valor", "req": "Obrigatório", "opt": "Opcional"},
}
TOKEN = re.compile(r"\[\[([A-Z]+\d+)\]\]")
# ASCII only: Chinese has no spaces, so "\S*\d\S*" swallowed a whole Chinese sentence as one "number"
NUMBERISH = re.compile(r"[A-Za-z0-9$.:/#%+\-]*\d[A-Za-z0-9$.:/#%+\-]*(?:\s?[ap]\.?m\.?(?![a-z]))?", re.I)  # "4:15 pm" is one fact
ANY_TOKEN = TOKEN


def fmt_date(d, lang):
    w = WEEK[lang][d.weekday()]
    if lang == "zh":
        return f"{d.month}月{d.day}日（{w}）"
    if lang == "vi":
        return f"{w}, ngày {d.day} tháng {d.month}"
    return f"{w}, {d.day} de {MONTH[lang][d.month - 1]}"


def num_kind(text, s, e):
    """Name each placeholder by meaning, so a small model is less likely to put two numbers in each other's place."""
    v, after = text[s:e], text[e:e + 12].lower()
    if re.fullmatch(r"\(?\d{3}\)?[-. ]?\d{3,4}(?:[-. ]\d{4})?", v):
        return "PHONE"
    if ":" in v or re.search(r"[ap]\.?m\.?$", v, re.I):
        return "TIME"
    m = re.match(r"\s*(hours?|days?|weeks?|minutes?|months?)", after)
    if m:
        return m.group(1).rstrip("s").upper() + "S"
    if re.match(r"\s*(st|nd|rd|th)\b", after) or re.fullmatch(r"\d+(st|nd|rd|th)", v):
        return "ORDINAL"
    return "NUMBER"


def mask(sentence, today):
    """Replace facts with placeholders. Returns (masked_text, {token: ("date", date) | ("text", str)}).
    today=None: a parent's own note. Dates stay as the parent typed them ("1/12" is Dec 1 in Spanish, Jan 12 in English)."""
    spans = []
    for d, s, e in find_dates(sentence, today) if today else []:
        wd = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s*$", sentence[:s], re.I)
        spans.append((wd.start() if wd else s, e, "DATE", ("date", d)))  # our formatter adds the weekday itself
    for v, s, e in find_money(sentence):
        if not any(a < e and s < b for a, b, _, _ in spans):
            spans.append((s, e, "MONEY", ("text", sentence[s:e])))
    for m in NUMBERISH.finditer(sentence):
        s, e = m.start(), m.end()
        while e > s and sentence[e - 1] in ".,;:)":
            e -= 1
        while s < e and sentence[s] in "(":
            s += 1
        if not any(a < e and s < b for a, b, _, _ in spans):
            spans.append((s, e, num_kind(sentence, s, e), ("text", sentence[s:e])))
    spans.sort()
    out, facts, pos, count = [], {}, 0, {}
    for s, e, kind, val in spans:
        count[kind] = count.get(kind, 0) + 1
        tok = f"{kind}{count[kind]}"
        facts[tok] = val
        out.append(sentence[pos:s] + f"[[{tok}]]")
        pos = e
    out.append(sentence[pos:])
    return "".join(out), facts


def validate(text, facts, allow=None):
    """Placeholders must come back exactly once each (only those in `allow` may appear), and no digits of its own."""
    allow = set(facts) if allow is None else allow
    if not isinstance(text, str) or not text.strip():
        return False, "empty"
    found = TOKEN.findall(text)
    if sorted(found) != sorted(allow):
        return False, "placeholders_changed"
    if re.search(r"\d", TOKEN.sub("", text)):
        return False, "model_wrote_numbers"
    return True, None


def in_language(out, src, lang):
    """Small models sometimes hand the English back unchanged; that is not a translation."""
    plain = ANY_TOKEN.sub("", out or "")
    if lang == "zh":
        letters = re.findall(r"[A-Za-z一-鿿]", plain)
        return bool(letters) and sum("一" <= c <= "鿿" for c in letters) / len(letters) > 0.5
    # count every word (accented letters included): "Đặt lịch online trước ngày" shares only "online" with the English
    a = re.findall(r"[^\W\d_]{2,}", plain.lower())
    b = set(re.findall(r"[^\W\d_]{2,}", ANY_TOKEN.sub("", src or "").lower()))
    return bool(a) and sum(w in b for w in a) / len(a) < 0.5


def fill(text, facts, lang):
    def sub(m):
        kind, val = facts[m.group(1)]
        return fmt_date(val, lang) if kind == "date" else val
    return TOKEN.sub(sub, text)


def prompt_for(lang, text):
    name = LANGS[lang]
    return (
        f"Translate this text from a paper notice into {name} for a parent who does not read English. "
        "Use plain, friendly words. Keep every [[...]] placeholder exactly as written. "
        f"Do not write any digits. Reply with only the {name} translation.\n\n"
        f"English: {text}\n{name}:"
    )


def translate_locked(text, facts, lang, generate):
    """Translate one masked string. Returns (translated_with_facts_filled, None) or (None, reason)."""
    if not text.strip():
        return "", None
    why = None
    for temp in (0.0, 0.5):  # second try with a little randomness: small models sometimes echo the English
        out = (generate(prompt_for(lang, text), temp) or "").strip().strip('"').strip()
        out = out.split("\n")[0].strip()
        ok, why = validate(out, facts)
        if ok and not in_language(out, text, lang):
            ok, why = False, "not_translated"
        if ok:
            return fill(out, facts, lang), None
    return None, why


def explain(items, lang, today, generate):
    """items: [{"task", "sentence", "deadline", "amount", "required"}]. generate(prompt, temperature) -> str."""
    if lang not in LANGS:
        raise ValueError("unsupported language")
    lab = LABELS[lang]
    out = []
    for it in items:
        ms, sfacts = mask(it.get("sentence") or "", today)
        mt, tfacts = mask(it.get("task") or "", today)
        try:
            task, why1 = translate_locked(mt, tfacts, lang, generate)
            sent, why2 = translate_locked(ms, sfacts, lang, generate)
        except NotRecorded:
            task, why1, sent, why2 = None, "not_recorded", None, "not_recorded"
        facts = []
        if it.get("deadline"):
            facts.append(f"{lab['due']}: {fmt_date(date.fromisoformat(it['deadline']), lang)}")
        if it.get("amount"):
            facts.append(f"{lab['amount']}: {it['amount']}")
        facts.append(lab["req"] if it.get("required") else lab["opt"])
        # each part stands on its own: a sentence that fails its check does not take a good title down with it
        out.append({"ok": task is not None and sent is not None, "task": task, "sentence": sent, "facts": facts,
                    "why": why1 or why2})
    return out


def _fill_one(val, lang):
    kind, v = val
    return fmt_date(v, lang) if kind == "date" else v
