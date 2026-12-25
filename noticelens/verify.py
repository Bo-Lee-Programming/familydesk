"""Quote check + rule-based date/amount verification.

Every item the model proposes must point at a sentence that really exists in the
transcript. Dates are re-read from that sentence by deterministic rules, so a
model that copies the right sentence but types the wrong date gets corrected,
and an item whose quote cannot be found is rejected.
"""
import difflib
import re
from datetime import date

QUOTE_SIM = 0.85
MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"])}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9
MON = (r"(january|february|march|april|may|june|july|august|september|october|november|december"
       r"|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)\.?")


def _mk(y, m, d, today):
    try:
        if not y:  # no year written: the nearest one ("January 8" on a December letter is next year)
            near = [date(k, int(m), int(d)) for k in (today.year - 1, today.year, today.year + 1)
                    if not (int(m) == 2 and int(d) == 29 and k % 4)]
            return min(near, key=lambda x: abs((x - today).days))
        y = int(y)
        if y < 100:
            y += 2000
        return date(y, int(m), int(d))
    except (ValueError, TypeError):
        return None


def find_dates(text, today):
    """Return [(date, start, end)] for every explicit date written in text."""
    if not text:
        return []
    t = text.lower()
    out = []
    pats = [
        (MON + r"\s+(\d{1,2})(?!\d)(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", lambda m: (m.group(3), MONTHS[m.group(1)], m.group(2))),
        (r"\b(\d{1,2})\s+" + MON + r"(?:,?\s+(\d{4}))?", lambda m: (m.group(3), MONTHS[m.group(2)], m.group(1))),
        (r"(?<![$.,\d])(?<!\$ )\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?\b", lambda m: (m.group(3), m.group(1), m.group(2))),
        (r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: (m.group(1), m.group(2), m.group(3))),
    ]
    taken = []
    for pat, parts in pats:
        for m in re.finditer(pat, t):
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            d = _mk(*parts(m), today)
            if d:
                out.append((d, m.start(), m.end()))
                taken.append((m.start(), m.end()))
    return sorted(out, key=lambda x: x[1])


def parse_dates(text, today):
    return [d for d, _, _ in find_dates(text, today)]


def norm_deadline(s, today):
    if not s or not isinstance(s, str):
        return None
    ds = parse_dates(s, today)
    return ds[0] if ds else None


def money(s):
    if s is None:
        return None
    m = re.search(r"\$?\s*(\d+(?:\.\d{1,2})?)", str(s))
    return float(m.group(1)) if m else None


def find_money(text):
    return [(float(m.group(1).replace(",", "")), m.start(), m.end())
            for m in re.finditer(r"\$\s*(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)", text or "")]


def _norm_with_map(s):
    """Lowercase, keep [a-z0-9$.:/ ], collapse spaces; also return index map back to s."""
    out, idx = [], []
    prev_space = True
    for i, ch in enumerate((s or "").lower()):
        if ch == "|":
            ch = " "
        if re.match(r"[a-z0-9$.:/]", ch):
            out.append(ch)
            idx.append(i)
            prev_space = False
        elif not prev_space:
            out.append(" ")
            idx.append(i)
            prev_space = True
    while out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def locate_quote(quote, text):
    """Find quote in text. Returns (start, end) character offsets in text, or None."""
    q, _ = _norm_with_map(quote)
    t, idx = _norm_with_map(text)
    if not q or not t:
        return None
    k = t.find(q)
    if k >= 0:
        return idx[k], idx[k + len(q) - 1] + 1
    n = len(q)
    step = max(1, n // 10)
    best, best_i = 0.0, -1
    for i in range(0, max(1, len(t) - n + 1), step):
        r = difflib.SequenceMatcher(None, q, t[i:i + n]).ratio()
        if r > best:
            best, best_i = r, i
    if best >= QUOTE_SIM:
        return idx[best_i], idx[min(best_i + n, len(idx)) - 1] + 1
    return None


def _line_around(text, start, end):
    a = text.rfind("\n", 0, start) + 1
    b = text.find("\n", end)
    return a, (len(text) if b < 0 else b)


def sentence_around(text, start, end):
    """Expand [start, end) to the enclosing sentence (or table row / line)."""
    a = max(text.rfind(". ", 0, start) + 2 if text.rfind(". ", 0, start) >= 0 else 0, text.rfind("\n", 0, start) + 1)
    cut = [i for i in (text.find(". ", end - 1), text.find("\n", end - 1)) if i >= 0]
    b = min(cut) + 1 if cut else len(text)
    return a, min(b, len(text))


COND_PATTERNS = [
    re.compile(r"\b(?:only )?if (?:you|your|they|the|a|students?|families|parents|residents)\b[^.;,\n]*", re.I),
    re.compile(r"\b(?:students|families|parents|residents|those) who [^.;,\n]*", re.I),
    re.compile(r"\bwho want(?:s)? to [^.;,\n]*", re.I),
]
OPTIONAL_WORDS = re.compile(r"\b(optional|if you would like|if you'd like|you may|(?:have|has) (?:the|a) right to|entitled to|may qualify)\b", re.I)
REQUIRED_WORDS = re.compile(r"\b(required|must|mandatory)\b", re.I)


def condition_rule(sentence):
    """Deterministic 'only if' detection. Returns (required or None, condition text or None)."""
    for p in COND_PATTERNS:
        m = p.search(sentence)
        if m:
            cond = re.split(r"\s(?:must|should|are asked|please)\b", m.group(0), maxsplit=1, flags=re.I)[0]
            return False, cond.strip().rstrip(",")
    if OPTIONAL_WORDS.search(sentence):
        return False, None
    if REQUIRED_WORDS.search(sentence):
        return True, None
    return None, None


def check_item(item, transcript, today):
    """Return a verified item dict with status and evidence spans.

    status:
      checked       quote found, and the date written there matches the deadline
      corrected     quote found, it contains exactly one date and the model's differs -> use the notice's date
      needs_review  quote found but the sentence has no explicit date (relative dates, "on that day")
      rejected      quote not found in the notice (made up / rewritten), or conflicting dates
    """
    dl = norm_deadline(item.get("deadline"), today)
    quote = item.get("quote") or ""
    span = locate_quote(quote, transcript)
    task = (item.get("task") or "").strip()
    res = {"task": task[:1].upper() + task[1:], "quote": quote, "model_deadline": dl.isoformat() if dl else None,
           "required": bool(item.get("required")), "span": span, "date_span": None, "amount_span": None}
    if not span:
        res.update(status="rejected", reason="quote_not_found", deadline=None)
        return res
    a, b = span
    sa, sb = sentence_around(transcript, a, b)
    res["sentence_span"] = (sa, sb)
    res["sentence"] = transcript[sa:sb].strip()
    rule_req, cond = condition_rule(transcript[sa:sb])
    res["model_required"] = res["required"]
    if rule_req is not None:
        res["required"] = rule_req
    res["condition"] = cond
    found =[(d, a + s, a + e) for d, s, e in find_dates(transcript[a:b], today)]
    if not found:  # e.g. table row where the model copied only the first cell: look at the whole line
        la, lb = _line_around(transcript, a, b)
        found = [(d, la + s, la + e) for d, s, e in find_dates(transcript[la:lb], today)]
    rel = None
    if not found:
        from .relative import relative_deadline  # local import: relative.py imports this module
        rel = relative_deadline(transcript[sa:sb], transcript, sa, today)
    if rel:
        res.update(status="computed", reason="relative_date_rule", deadline=rel["deadline"].isoformat(),
                   how=rel["how"], anchor_span=rel["anchor_span"], anchor_date=rel["anchor_date"])
        if dl and dl != rel["deadline"]:
            res["model_said"] = dl.isoformat()
    elif not found:
        if not dl:  # real sentence, but neither the notice nor the model gives a date: keep it, never drop silently
            res.update(status="needs_review", reason="no_date_given", deadline=None)
        else:
            res.update(status="needs_review", reason="no_date_in_sentence", deadline=dl.isoformat())
    else:
        hit = [f for f in found if f[0] == dl]
        if hit:
            res.update(status="checked", deadline=dl.isoformat(), date_span=hit[0][1:])
        elif len({f[0] for f in found}) == 1:
            res.update(status="corrected", reason="date_taken_from_notice", deadline=found[0][0].isoformat(),
                       date_span=found[0][1:])
        else:
            res.update(status="rejected", reason="date_conflict", deadline=dl.isoformat() if dl else None)
    # amount: must be written in the quoted sentence (or its line)
    amt = money(item.get("amount"))
    if amt is not None and res["status"] != "rejected":
        la, lb = _line_around(transcript, a, b)
        hits = [(v, la + s, la + e) for v, s, e in find_money(transcript[la:lb]) if abs(v - amt) < 0.005]
        if hits:
            res["amount"] = f"${amt:,.2f}".replace(".00", "")
            res["amount_span"] = hits[0][1:]
        else:
            res["amount"] = None
            res["amount_note"] = "model_amount_not_in_notice"
    else:
        res["amount"] = None
    return res
