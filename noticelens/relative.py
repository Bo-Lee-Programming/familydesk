"""Rule-based arithmetic for relative deadlines.

Small vision models get "within 10 days of the date of this letter" wrong almost every time
(pre-event test: 0 of 3 models right). These rules find the anchor date written elsewhere in the
notice (the letter date, the appointment date, the date mentioned just before) and do the
arithmetic in code. Every result carries a plain-English explanation and the anchor's position,
so the user can see exactly how the date was worked out.
"""
import re
from datetime import timedelta

from .verify import find_dates

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WD = "(" + "|".join(WEEKDAYS) + ")"
NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
       "ten": 10, "eleven": 11, "twelve": 12, "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30}
ORD = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
N = r"(\d{1,3}|" + "|".join(NUM) + r")"
LETTER = r"(?:the date (?:of|on) (?:this|the) (?:letter|notice)|this (?:letter|notice)'?s? date|this (?:letter|notice)|the (?:letter|notice) date)"


def _n(s):
    return int(s) if s.isdigit() else NUM[s.lower()]


def _fmt(d):
    return f"{d:%b} {d.day}"


def letter_date(transcript, today):
    """The date the notice was written: a dated header line, else the first date in the first 4 lines."""
    lines = transcript.splitlines()
    pos = 0
    first = None
    for i, line in enumerate(lines):
        ds = find_dates(line, today)
        if ds:
            d, s, e = ds[0]
            span = (pos + s, pos + e)
            if re.search(r"\b(date|dated|posted|issued)\b", line, re.I) and not re.search(r"\bdue\b", line, re.I):
                return d, span
            if first is None and i < 4:
                first = (d, span)
        pos += len(line) + 1
    return first if first else (None, None)


def appointment_date(transcript, today):
    for m in re.finditer(r"[^.\n]*\b(appointment|visit|cleaning|check-?up)\b[^.\n]*", transcript, re.I):
        ds = find_dates(m.group(0), today)
        if ds:
            d, s, e = ds[0]
            return d, (m.start() + s, m.start() + e)
    return None, None


def previous_date(transcript, before, today, skip=None):
    cands = [(d, (s, e)) for d, s, e in find_dates(transcript[:before], today) if (s, e) != skip]
    return cands[-1] if cands else (None, None)


def _add_business_days(d, n):
    while n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def relative_deadline(sentence, transcript, sentence_start, today):
    """Return {"deadline", "how", "anchor_span"} or None when the sentence has no rule we trust."""
    s = sentence.lower()
    ld, lspan = letter_date(transcript, today)

    m = re.search(r"within " + N + r" (business |working |calendar )?(day|week)s?(?: (?:of|from|after) " + LETTER + r")?", s)
    if m and ld:
        n = _n(m.group(1))
        if m.group(3) == "week":
            d, unit = ld + timedelta(weeks=n), f"{n} week{'s' * (n > 1)}"
        elif m.group(2) in ("business ", "working "):
            d, unit = _add_business_days(ld, n), f"{n} business days"
        else:
            d, unit = ld + timedelta(days=n), f"{n} days"
        return {"deadline": d, "how": f"{unit} after the letter date ({_fmt(ld)})", "anchor_span": lspan}

    m = re.search(r"\b(" + "|".join(ORD) + r") " + WD + r" (?:after|following) " + LETTER, s)
    if m and ld:
        k, wd = ORD[m.group(1)], WEEKDAYS.index(m.group(2))
        d, seen = ld, 0
        while seen < k:
            d += timedelta(days=1)
            seen += d.weekday() == wd
        return {"deadline": d, "how": f"the {m.group(1)} {m.group(2).title()} after the letter date ({_fmt(ld)})",
                "anchor_span": lspan}

    m = re.search(r"\b(\d{1,3}) hours? (?:before|prior to) (?:your|the) (appointment|visit)", s)
    if m:
        ad, aspan = appointment_date(transcript, today)
        if ad:
            days = -(-int(m.group(1)) // 24)
            return {"deadline": ad - timedelta(days=days),
                    "how": f"{m.group(1)} hours before the {m.group(2)} on {_fmt(ad)}", "anchor_span": aspan}

    m = re.search(r"\b(?:at|to|for|on|before) (?:the |your )?(visit|appointment|check-?in)\b", s)
    if m:
        ad, aspan = appointment_date(transcript, today)
        if ad:
            return {"deadline": ad, "how": f"the {m.group(1).lower()} day ({_fmt(ad)})", "anchor_span": aspan}

    if re.search(r"\b(on|by) (that|the same) day\b", s):
        pd, pspan = previous_date(transcript, sentence_start, today, skip=lspan)
        if pd:
            return {"deadline": pd, "how": f"\"that day\" refers to {_fmt(pd)}, mentioned just before", "anchor_span": pspan}

    m = re.search(r"\b(?:before|by|until) " + WD + r"(?: (morning|noon|afternoon|evening|night))?\b", s)
    if m and ld:
        wd = WEEKDAYS.index(m.group(1))
        d = ld + timedelta(days=1)
        while d.weekday() != wd:
            d += timedelta(days=1)
        return {"deadline": d, "how": f"the first {m.group(1).title()} after the notice date ({_fmt(ld)})",
                "anchor_span": lspan}
    return None
