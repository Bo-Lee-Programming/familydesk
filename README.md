# FamilyDesk

**A school-paperwork office for families who don't read English well.** Photograph every paper your children bring
home — letters, forms, bills, report cards, bus notices, appointment letters — or paste messages from the school app.
FamilyDesk reads them on your own computer, sorts them by child, builds one family calendar, spots changed dates and
time clashes, adds up what you owe, explains it in your language, and writes your English replies to the school.
Papers and letters never leave it.

![This week, in Spanish](docs/screens/02_week_es.png)

## Try it without installing anything

```
python -m http.server 8790 --bind 127.0.0.1 --directory web
```

Open http://127.0.0.1:8790 and press **Try the demo family**. This is not a mock-up: FamilyDesk's own Python runs inside the
page (with [Pyodide](https://pyodide.org), loaded from jsDelivr), so sorting, dates, clashes, letters and checks are worked out
live. One thing is recorded: **the AI model's answers**, saved from the local model by `tools/record_answers.py` and looked up by
the exact file and question. A paper or sentence that was not recorded gets "needs the local AI", never an invented answer. A
yellow line on every page says this. The family and all papers are fictional.

## What it does

| | |
|---|---|
| **Inbox** | Photos (several at once, from a phone on the same Wi-Fi too) or pasted text. Each paper gets a **type** (notice, form, bill, report card, bus, appointment) and a **child** — or "all children" for district notices. If FamilyDesk can't tell whose paper it is, it asks. |
| **Understand** | What to do, by when, how much, required or optional ("only if your child…"), each linked to the sentence it came from. Relative dates ("within 10 days of this letter", "48 hours before your appointment") are worked out in code with the working shown. Forms: the blanks and tick boxes are found and pre-filled from the family profile (never the signature). Report cards: scores explained in plain words, weakest subject highlighted, questions for the teacher suggested. |
| **One family plan** | All children, all schools, one timeline and calendar. **Changed dates** (a correction letter) replace the old date, with old and new sentences side by side. **Duplicates** (the same reminder on paper and in the app) count once. **Clashes** (Sofia's conference vs Daniel's concert) are flagged. When it depends on something no paper says — "Students in band must arrive by 3:30" — it asks: *Is Daniel in the band?* **Money due** is added up. School closures are shown. |
| **Answer the school** | Suggested replies: book the conference (or say that none of the offered times works and ask for another time or a call), return the form, ask for an interpreter (a legal right), early-pickup note, ask about fee help, questions about the report card, late note. The parent taps answers and may add a sentence in their own language; FamilyDesk writes the English letter and shows what it says in the parent's language. |
| **Waiting on the school** | A request marked as sent stays open, with the days it has waited, until the parent says the school answered. After three school days (weekends and closures not counted) FamilyDesk offers one short follow-up letter — only one. |
| **Your language** | The whole interface in English, Spanish, Chinese, Vietnamese and Portuguese; to-dos and events explained in the parent's language; the weekly summary can be read aloud (by the browser's own voice, which in some browsers is an online service). |
| **When things go wrong** | Same photo added twice → "already added" with a link. Paper added while the AI was off → kept, with *Try again*. Blurry or non-document photo → stopped before any AI runs. Can't tell whose paper → asks. Conflicting papers → both sentences shown. Past the deadline → late note offered. AI not running / model missing → says how to fix it. A translation that fails a check → warning, facts shown instead. Earlier data is always kept. |

## How the AI is used — and checked

The AI is a small vision-language model (`qwen3-vl:2b-instruct`, 4-bit) running locally through [Ollama](https://ollama.com).
It reads the papers, labels them, lists to-dos with the sentence they came from, suggests report-card questions and
translates. Its to-dos, labels and translations are checked by code before the family sees them. The transcript itself is not, so the photo is shown next to it:

- **Every to-do must quote the paper.** The quote is looked up in the transcript; the date is re-read from it
  (when the sentence has none, the AI's date is marked "Please check"). Items whose quote isn't in the transcript are dropped and listed.
- **Paper type: AI + evidence.** "Form" needs tick boxes or blanks, "bill" needs a balance or amount due. When the AI's
  label has no evidence on the paper, the keywords win (3 papers of the scanned week and 4 of the photographed one in our last runs).
- **Whose paper: rules only** (child's name, school, grade, teacher). If they don't point to one child, it asks.
- **Dates and times worked out in code** — relative deadlines, conference slots vs other events, bus time changes.
- **Replies: facts from code, words from AI.** In the English letter, yes/no answers, names, dates, times and amounts
  come from the paper, the parent's taps and the family profile. Only the parent's own sentence is translated by the AI, with
  numbers, **safety words** (allergies, asthma, inhaler, insulin…) and **weekdays** locked as placeholders. Then the
  letter is checked: numbers kept, "no / not" kept, locked words present, and every date, time and amount outside the parent's own
  sentence is compared with the school's paper. These checks compare facts. They cannot tell whether the meaning is right, so the page shows the letter
  in the parent's language and asks her to read it before sending. The fixed sentences of a letter were written ahead of time in
  every language; only the parent's own sentence and the suggested questions are translated back by the AI.
- **Permission is the parent's.** The Yes/No on a form is never ticked in advance, and no letter is written without it.

## Evaluation (`eval/eval_family.py`; results in `eval/results/`, measured Dec 25, 2026; the parent notes on Dec 24)

**The Garcia family's week** (fictional: 2 children, 2 schools), end to end, 3 runs each from an empty database, live model:

| | Clean scans (11 images + 1 message) | Phone-style photos, made by script (12 images + 1 message) |
|---|---|---|
| Paper type / whose paper | 10/10 and 11/11 in 3/3 runs | 10/10 and 11/11 in 3/3 runs |
| Letter dates | 10/10 in 3/3 runs | 10/10 in 3/3 runs |
| Expected to-dos / timed events | 6/6 and 4/4 in 3/3 runs | 6/6 and 4/4 in 3/3 runs |
| Asks about the band; if yes, no slot is free; if no, 3:30 is free | right in 3/3 runs | right in 3/3 runs |
| Changed deadline, duplicate, $20.50 due, closures, blurry photo stopped, replies, report card, form fields, two failure paths | right in 3/3 runs | right in 3/3 runs |
| Seconds for all papers (RTX 2060 laptop, other programs running) | 49–56 | 53, 60 and once 527 |

The papers and the expected answers were written by us, and the rules were developed on these same papers, so this shows that
the parts work together, not how often FamilyDesk is right on real families' letters.

**20 parent notes** (Spanish, Portuguese, Vietnamese, Chinese) translated to English by the same model:

| | FamilyDesk | Same model, plain |
|---|---|---|
| Safety words and weekdays right (14 notes) | **13/14** | 9/14 |
| "No / not" kept | 19/20 | 20/20 |
| Numbers kept | 19/20 | 20/20 |

The plain model turned "maní" (peanut) into "manioc", "amendoim" (peanut) into "almonds", Portuguese "quinta-feira" (Thursday) into "Friday" and Vietnamese "thứ Ba" (Tuesday) into "Wednesday". FamilyDesk's one failure is a Chinese note: with the words locked, no translation passed the checks, although the model alone translated it correctly. The parent is told the note was left out. The checks do not see every mistake: a Vietnamese note about a child came out as "I don't go on outdoor activities" in both columns, another said "your child" instead of "my child", and "Sofía is not going" became "So far, Sofía is not going". All three passed. Deliberately broken English (negation flipped, number changed, safety word swapped) was caught 33/33 times.

**Correction.** Until Dec 24 this page reported "every check right". One of those checks was wrong: our answer key said the 3:30
conference slot was free, and the app recommended it, although the concert notice says band students must arrive by 3:30. We
fixed the app and the answer key, added checks for letter dates and arrival times, and measured again. The old results are kept
in `eval/results/before_20261224/`.

`python -m unittest discover -s tests` replays the week from the recorded answers (49 tests, no AI needed).
`python tools/check_page.py` walks through the browser demo in headless Chromium.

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
model sometimes misses a to-do (every unused date is still listed under the paper). Locking words can make the English of the parent's note clumsy ("My daughter is asthma"; the model alone wrote
"has asthma"). The checks compare facts, not meaning or grammar. When a paper gives no end time, an event is assumed to last one hour. The interface text in Spanish, Chinese, Vietnamese and
Portuguese was written with AI help and has not been proofread by native speakers. Translations of AI wording can be imperfect; dates, amounts and safety words are always shown by code.

## Code

```
server.py                 local web server (standard library)
familydesk/understand.py  paper type, whose paper, forms, report cards, events, corrections
familydesk/intake.py      bring a paper in and store its to-dos and events
familydesk/week.py        the family plan: changes, duplicates, clashes, money, suggested replies
familydesk/replies.py     answers to the school: templates, locked translation, checks, back-translation
familydesk/phrases.py     every fixed letter sentence, written ahead of time in the four other languages
noticelens/               the reading engine (transcript, quote check, date rules, locked translation)
static/                   the page (plain JS) and interface text in 5 languages
familydesk/app.py         the app itself; the local server and the browser demo both call it
browser/, web/            the no-install demo: its sources, and the page built by tools/build_web.py
demo/                     the fictional Garcia family's papers, expected answers, recorded AI answers
eval/, tests/             evaluation with the live model; regression tests
```

Built from November to December 2026. The project existed before December: what was built when, in three dated stages:
[`docs/START_POINT.md`](docs/START_POINT.md). AI-assisted development and how it was checked:
[`DEVELOPMENT_LOG.md`](DEVELOPMENT_LOG.md). License: MIT. Third-party: Ollama (MIT), Qwen3-VL 2B (Apache-2.0), Pillow; the browser demo also loads Pyodide (MPL-2.0).
School, clinic and place names are invented; ParentSquare is a trademark of its owner and is not connected with this project.
