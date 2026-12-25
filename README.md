# FamilyDesk

![Illustrative photo (AI-generated, not a real event)](docs/hero.jpg)

**A school-paperwork office for families who don't read English well.** Photograph every paper your children bring
home — letters, forms, bills, report cards, bus notices, appointment letters — or paste messages from the school app.
FamilyDesk reads them on your own computer, sorts them by child, builds one family calendar, spots changed dates and
time clashes, adds up what you owe, explains it in your language, and writes your English replies to the school.
Nothing is uploaded anywhere.

![This week, in Spanish](docs/screens/02_week_es.png)

## What it does

| | |
|---|---|
| **Inbox** | Photos (several at once, from a phone on the same Wi-Fi too) or pasted text. Each paper gets a **type** (notice, form, bill, report card, bus, appointment) and a **child** — or "all children" for district notices. If FamilyDesk can't tell whose paper it is, it asks. |
| **Understand** | What to do, by when, how much, required or optional ("only if your child…"), each linked to the sentence it came from. Relative dates ("within 10 days of this letter", "48 hours before your appointment") are worked out in code with the working shown. Forms: the blanks and tick boxes are found and pre-filled from the family profile (never the signature). Report cards: scores explained in plain words, weakest subject highlighted, questions for the teacher suggested. |
| **One family plan** | All children, all schools, one timeline and calendar. **Changed dates** (a correction letter) replace the old date, with old and new sentences side by side. **Duplicates** (the same reminder on paper and in the app) count once. **Clashes** (Sofia's conference slot vs Daniel's concert) are flagged with a free alternative. **Money due** is added up. School closures are shown. |
| **Answer the school** | Suggested replies: book the conference, return the form, ask for an interpreter (a legal right), early-pickup note, ask about fee help, questions about the report card, late note. The parent taps answers and may add a sentence in their own language; FamilyDesk writes the English letter and shows what it says in the parent's language. |
| **Your language** | The whole interface in English, Spanish, Chinese, Vietnamese and Portuguese; to-dos and events explained in the parent's language; the weekly summary can be read aloud. |
| **When things go wrong** | Same photo added twice → "already added" with a link. Paper added while the AI was off → kept, with *Try again*. Blurry or non-document photo → stopped before any AI runs. Can't tell whose paper → asks. Conflicting papers → both sentences shown. Past the deadline → late note offered. AI not running / model missing → says how to fix it. A translation that fails a check → warning, facts shown instead. Earlier data is always kept. |

## How the AI is used — and checked

The AI is a small vision-language model (`qwen3-vl:2b-instruct`, 4-bit) running locally through [Ollama](https://ollama.com).
It reads the papers, labels them, lists to-dos with the sentence they came from, suggests report-card questions and
translates. Everything it says is checked by code before the family sees it:

- **Every to-do must quote the paper.** The quote is looked up in the transcript; the date is re-read from it. Items
  whose quote isn't on the paper are dropped and listed.
- **Paper type: AI + evidence.** "Form" needs tick boxes or blanks, "bill" needs a balance or amount due. When the AI's
  label has no evidence on the paper, the keywords win (4 of 11 demo papers — e.g. a correction letter that only
  *mentions* a permission slip).
- **Whose paper: rules only** (child's name, school, grade, teacher), never a guess.
- **Dates and times worked out in code** — relative deadlines, conference slots vs other events, bus time changes.
- **Replies: facts from code, words from AI.** In the English letter, yes/no answers, names, dates, times and amounts
  come from the parent's taps and the family profile. Only the parent's own sentence is translated by the AI, with
  numbers, **safety words** (allergies, asthma, inhaler, insulin…) and **weekdays** locked as placeholders. Then three
  checks — numbers kept, "no / not" kept, locked words present — and a back-translation the parent reads before sending.

## Evaluation (`eval/eval_family.py`; results in `eval/results/`)

A 2:50 demo video recorded from the real app by script (no voice, captions) is in `docs/video/familydesk_demo.mp4`.

**The Garcia family's week** (fictional: 2 children, 2 schools, 11 photos + 1 pasted message), end to end, 3 independent runs:
every run got paper type 10/10, child 11/11, expected to-dos 6/6, timed events 4/4, the changed deadline, the duplicate,
the conference clash with the free slot, required money due $20.50, both closure days, the blurry photo, all 6 suggested replies,
the report-card scores and the 5 form fields — plus two failure paths: a message naming no child (it asks whose paper it is) and a deadline already past (it offers a late note). About 25 seconds for all 12 papers on a laptop GPU.

**The same week as phone photos** (`demo/photos/`: each paper photographed on a table at an angle, uneven light, shadow, grain, JPEG — plus a denser weekly newsletter): again every check right in 3/3 runs, plus the newsletter's picture retake ("bring $15 on that day", worked out as Dec 3, optional) and science-fair deadline, and the PTA meeting at 6:30 pm. ~40 seconds for 13 papers. (`eval/results/family_summary_photos.md`)

The first photo run failed several checks — that is how we found that the blur check rejected real phone photos (see `DEVELOPMENT_LOG.md`).

**20 parent notes** (Spanish, Portuguese, Vietnamese, Chinese) translated to English by the same model:

| | FamilyDesk | Same model, plain |
|---|---|---|
| Safety words and weekdays right (14 notes) | **13/14** | 8/14 — "maní" (peanut) → "corn", "amendoim" → "almond", "quinta-feira" (Thursday) → "Friday", "thứ Ba" (Tuesday) → "Wednesday" |
| "No / not" kept | 19/20 | 20/20 |
| Numbers kept | 19/20 | 20/20 |

The one FamilyDesk failure is a Chinese note the model would not translate; the check catches it and the parent is
warned instead of being shown a wrong letter. Deliberately broken English (negation flipped, number changed, safety
word swapped) was caught 33/33 times.

## Run it

Requirements: Python 3.10+ with Pillow, and Ollama (both free).

```
pip install pillow
ollama pull qwen3-vl:2b-instruct-q4_K_M
start.bat                              # Windows; or: python server.py
```

Open http://127.0.0.1:8770. Family tab → **Try the demo family** loads the Garcia week. Phone: `python server.py --lan`
and open the address shown on the Inbox page. Reproducible demo date: `python server.py --today 2026-11-22`.
Settings: `NOTICELENS_OLLAMA` (default `http://127.0.0.1:11434`), `NOTICELENS_MODEL`.

No account, no API key, no internet after installing. Data lives in `data/` (SQLite + your photos).

## Limits

English-language papers, printed (not handwritten). Tested on synthetic papers, not on real families' letters. The 2B
model sometimes misses a to-do (every unused date is still listed under the paper) and writes clumsy English in the
parent's note (e.g. "My daughter is asthma"); the meaning checks catch wrong facts, not grammar. Translations of AI
wording can be imperfect; dates, amounts and safety words are always shown by code.

## Code

```
server.py                 local web server (standard library)
familydesk/understand.py  paper type, whose paper, forms, report cards, events, corrections
familydesk/intake.py      bring a paper in and store its to-dos and events
familydesk/week.py        the family plan: changes, duplicates, clashes, money, suggested replies
familydesk/replies.py     answers to the school: templates, locked translation, checks, back-translation
noticelens/               the reading engine (transcript, quote check, date rules, locked translation)
static/                   the page (plain JS) and interface text in 5 languages
demo/                     the fictional Garcia family's papers and expected answers
eval/                     evaluation
```

Prepared for SLAY HACKS 2026 (development period from 2026-11-07). How it was built, in two dated stages:
[`docs/START_POINT.md`](docs/START_POINT.md). AI-assisted development and how it was checked:
[`DEVELOPMENT_LOG.md`](DEVELOPMENT_LOG.md). License: MIT. Third-party: Ollama (MIT), Qwen3-VL 2B (Apache-2.0), Pillow.
