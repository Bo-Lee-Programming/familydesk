"""Photo -> quality check -> local model transcript -> local model extraction -> verification."""
import base64
import functools
import hashlib
import io
import json
import os
import time
import urllib.error
import urllib.request
from datetime import date

from PIL import Image, ImageFilter, ImageOps, ImageStat

import re

from .verify import REQUIRED_WORDS, check_item, find_dates, sentence_around

OLLAMA_URL = os.environ.get("NOTICELENS_OLLAMA", "http://127.0.0.1:11434")
MODEL = os.environ.get("NOTICELENS_MODEL", "qwen3-vl:2b-instruct-q4_K_M")
BLUR_MIN = float(os.environ.get("NOTICELENS_BLUR_MIN", "30"))

TRANSCRIBE = ("Transcribe all text in this image exactly as written, line by line, keeping table rows on one line "
              "with cells separated by ' | '. Do not add commentary. If the image contains no readable document "
              "text, reply with exactly: UNREADABLE")


def extract_prompt(today):
    return (
        "You read paper notices for a family. Today is " + today.isoformat() + ".\n"
        "List every action the reader must or may take that has a deadline or a specific date "
        "(returning forms, paying, registering, booking, attending an appointment). "
        "Do not list events that need no action from the reader.\n"
        "Reply with JSON only, in this shape:\n"
        '{"status": "ok" | "unreadable" | "not_a_notice",\n'
        ' "items": [{"task": "short description",\n'
        '            "deadline": "YYYY-MM-DD",\n'
        '            "amount": "$ amount or null",\n'
        '            "required": true or false,\n'
        '            "quote": "the exact sentence or table row from the notice that states this action"}]}\n'
        "Use required=false when the notice says the action is optional or only applies in some cases. "
        "If the image is too blurry to read, use status unreadable. If it is not a notice or letter, use status not_a_notice."
    )


class ServiceDown(Exception):
    pass


class NotRecorded(ServiceDown):
    """The no-install browser demo has no recorded answer for this question. It never makes one up."""


# Browser demo and tests: {key: the local model's real answer}. None = ask the local model.
TIMEOUT = 180  # seconds for one answer
RECORDED = None


def answer_key(prompt, photo_sha, as_json, temperature):
    """The question, and which uploaded file it is about. The file's own hash, not the picture we re-encode for the
    model: the same photo re-encodes to different PNG bytes in a browser and on a desktop."""
    return hashlib.sha256(json.dumps([MODEL, prompt, photo_sha, bool(as_json), float(temperature)]).encode()).hexdigest()[:32]


def quality(img):
    """Sharpness of the text strokes: the 99.5th-percentile edge strength (0-255).
    Looks only at the strongest edges, so a table or background around the paper does not drag it down.
    Clean scans ~240, phone photos 55-90, a shaky blurry photo 6-25. (The first version averaged all edges and
    rejected real phone photos as "too blurry".)"""
    from PIL import ImageChops
    g = ImageOps.grayscale(img)
    g.thumbnail((1200, 1200))
    dx = ImageChops.difference(g, ImageChops.offset(g, 1, 0))
    dy = ImageChops.difference(g, ImageChops.offset(g, 0, 1))
    m = ImageChops.lighter(dx, dy).crop((1, 1, g.width - 1, g.height - 1))
    h = m.histogram()
    k, c = sum(h) * 0.995, 0
    for v, cnt in enumerate(h):
        c += cnt
        if c >= k:
            return v
    return 255


_asking = []  # one entry per question the model is working on


def health():
    if RECORDED is not None:
        return {"ok": True, "recorded": True, "model": MODEL, "error": None}
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=3) as r:
            names = [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception as e:
        if _asking:  # it is answering us right now: slow to reply on a loaded computer, but running
            return {"ok": True, "url": OLLAMA_URL, "model": MODEL, "error": None}
        return {"ok": False, "url": OLLAMA_URL, "model": MODEL, "error": f"{type(e).__name__}"}
    return {"ok": MODEL in names, "url": OLLAMA_URL, "model": MODEL, "models": names,
            "error": None if MODEL in names else "model_not_installed"}


def _call(prompt, photo, as_json, temperature=0):
    """photo: None, or (sha256 of the uploaded file, function that returns the picture as base64 PNG)."""
    key = answer_key(prompt, photo[0] if photo else None, as_json, temperature)
    if RECORDED is not None:
        if key not in RECORDED:
            raise NotRecorded("not_recorded")
        return RECORDED[key]
    return _ask_ollama(prompt, photo[1]() if photo else None, as_json, temperature)


def _ask_ollama(prompt, img_b64, as_json, temperature):
    body = {"model": MODEL, "prompt": prompt, "images": [img_b64] if img_b64 else [], "stream": False,  # noqa
            "options": {"temperature": temperature, "num_ctx": 4096, "seed": 7}, "keep_alive": "15m"}
    if as_json:
        body["format"] = "json"
    req = urllib.request.Request(OLLAMA_URL + "/api/generate", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    _asking.append(1)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read()).get("response", "")
    except urllib.error.HTTPError as e:
        raise ServiceDown("model_not_installed" if e.code == 404 else f"http {e.code}") from e
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise ServiceDown(str(e)) from e
    finally:
        _asking.pop()


ACTION_WORDS = re.compile(r"\b(due|by|before|deadline|return|submit|pay|register|sign|bring|book|complete|reply|send)\b", re.I)


def clean_transcript(t):
    """Models sometimes answer in Markdown: drop table separator rows and outer pipes, keep ' | ' between cells."""
    out = []
    for line in t.strip().splitlines():
        if re.fullmatch(r"\s*\|?[\s:|-]*-[\s:|-]*\|?\s*", line):
            continue
        line = re.sub(r"^\s*\|\s*", "", line)
        line = re.sub(r"\s*\|\s*$", "", line)
        line = re.sub(r"\s*\|\s*", " | ", line)
        out.append(line.replace("**", ""))
    if len(out) == 1 and out[0].count(" | ") >= 2:  # the whole page came back as one "table row": the bars are line breaks
        out = out[0].split(" | ")
    # the model sometimes appends "UNREADABLE" for a part it could not read, or copies "cut here" marks
    while out and out[-1].strip().upper() in ("UNREADABLE", "CUT HERE", ""):
        out.pop()
    out = [l for l in out if l.strip().lower() != "cut here"]
    return chr(10).join(out)


def other_dates(transcript, shown, today):
    """Safety net for misses: every explicit date that no to-do uses, with its sentence."""
    used = [it.get("sentence_span") or it.get("span") for it in shown if it.get("span")]
    used += [it["anchor_span"] for it in shown if it.get("anchor_span")]  # e.g. the letter date a deadline was counted from
    seen, out = set(), []
    for d, a, b in find_dates(transcript, today):
        sa, sb = sentence_around(transcript, a, b)
        if any(u and u[0] < sb and sa < u[1] for u in used) or (sa, sb) in seen:
            continue
        seen.add((sa, sb))
        sent = transcript[sa:sb].strip()
        out.append({"date": d.isoformat(), "span": (sa, sb), "date_span": (a, b), "sentence": sent,
                    "maybe_todo": bool(REQUIRED_WORDS.search(sent) or ACTION_WORDS.search(sent))})
    return out


RANK = {"checked": 0, "corrected": 1, "needs_review": 2}


def merge_same_sentence(items):
    """One sentence + one date = one to-do ("return the slip and the $12 fee" is a single errand)."""
    out = []
    for it in items:
        twin = next((o for o in out if o.get("sentence_span") and o["sentence_span"] == it.get("sentence_span")
                     and (o["deadline"] == it["deadline"] or not o["deadline"] or not it["deadline"])), None)
        if not twin:
            out.append(dict(it, merged=1))
            continue
        twin["task"] = f'{twin["task"]} + {it["task"][0].lower()}{it["task"][1:]}'
        twin["merged"] += 1
        twin["span"] = (min(twin["span"][0], it["span"][0]), max(twin["span"][1], it["span"][1]))
        for k in ("deadline", "amount", "amount_span", "date_span", "condition"):
            twin[k] = twin.get(k) or it.get(k)
        twin["required"] = twin["required"] or it["required"]
        if RANK[it["status"]] > RANK[twin["status"]]:
            twin["status"], twin["reason"] = it["status"], it.get("reason")
    return out


def _png_b64(img):
    img = img.copy()
    img.thumbnail((1600, 1600))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _down(e):
    known = str(e) if str(e) in ("model_not_installed", "not_recorded") else "service_down"
    return {"ok": False, "error": known, "detail": str(e), "url": OLLAMA_URL, "model": MODEL}


def analyze(image_bytes, today=None, force=False):
    today = today or date.today()
    t0 = time.time()
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        return {"ok": False, "error": "not_an_image"}
    sharp = quality(img)
    if sharp < BLUR_MIN and not force:
        return {"ok": False, "error": "too_blurry", "sharpness": sharp, "threshold": BLUR_MIN}
    photo = (hashlib.sha256(image_bytes).hexdigest(), functools.cache(lambda: _png_b64(img)))
    try:
        transcript = clean_transcript(_call(TRANSCRIBE, photo, False))
        if transcript.upper().startswith("UNREADABLE") or len(transcript) < 15:
            return {"ok": False, "error": "unreadable", "sharpness": sharp, "transcript": transcript}
        raw = _call(extract_prompt(today), photo, True)
    except ServiceDown as e:
        return _down(e)
    return _finish(transcript, raw, today, t0, sharp)


def analyze_text(text, today=None):
    """Same pipeline for text a parent pasted from an email or a school app (no photo, no transcription step)."""
    today = today or date.today()
    t0 = time.time()
    transcript = clean_transcript(text or "")
    if len(transcript) < 15:
        return {"ok": False, "error": "unreadable", "transcript": transcript}
    try:
        prompt = (extract_prompt(today)
                  .replace("If the image is too blurry to read, use status unreadable. ", "")
                  .replace("If it is not a notice or letter, use status not_a_notice.",
                           "If the text is not a notice or message to families, use status not_a_notice."))
        raw = _call(prompt + "\n\nThe message (text, not an image):\n" + transcript, None, True)
    except ServiceDown as e:
        return _down(e)
    return _finish(transcript, raw, today, t0, None)


def ask_json(prompt, temperature=0):
    """Text-only JSON request; returns {} when the reply is not JSON."""
    try:
        return json.loads(_call(prompt, None, True, temperature))
    except (ValueError, TypeError):
        return {}


def _finish(transcript, raw, today, t0, sharp):
    try:
        parsed = json.loads(raw)
        items = [i for i in (parsed.get("items") or []) if isinstance(i, dict)]
        status = str(parsed.get("status", "ok")).lower()
    except Exception:
        items, status = [], "bad_json"
    checked = [check_item(i, transcript, today) for i in items]
    shown = merge_same_sentence([c for c in checked if c["status"] != "rejected"])
    shown.sort(key=lambda c: (c["deadline"] or "9999"))
    rejected = [c for c in checked if c["status"] == "rejected"]
    # The model sometimes calls a real letter "not a notice" and returns no items. Only believe it when the
    # transcript has no dates at all; otherwise show the page so "Other dates" still lists what is there.
    if status == "not_a_notice" and not shown and not find_dates(transcript, today):
        return {"ok": False, "error": "not_a_notice", "sharpness": sharp, "transcript": transcript}
    return {"ok": True, "model": MODEL, "today": today.isoformat(), "sharpness": sharp, "seconds": round(time.time() - t0, 1),
            "transcript": transcript, "items": shown, "rejected": rejected, "model_status": status,
            "other_dates": other_dates(transcript, shown, today)}


def explain_items(items, lang, today=None):
    from . import explain
    today = today or date.today()
    try:
        return {"ok": True, "lang": lang, "items": explain.explain(items, lang, today, lambda p, t: _call(p, None, False, t))}
    except ServiceDown as e:
        return _down(e)
