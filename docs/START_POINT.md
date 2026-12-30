# How FamilyDesk was built (dated)

Stages 1 and 2 were built in November 2026, before December; stage 3 was built in December 2026. The code was first put
in this git repository on Dec 24, so the commits start there.

## Stage 1 (Nov 8 – Nov 13): NoticeLens

A single-paper reader called NoticeLens: photo → transcript → to-dos → quote check → cards next to the
highlighted notice, "other dates" list, calendar export, blurry-photo and AI-offline handling; a synthetic test set of
28 single notices; a comparison of three local vision models. In this repository it lives on as the `noticelens/`
reading engine.

## Stage 2 (from Nov 21): FamilyDesk

Everything else, which is most of the product:

| Built in stage 2 | Where |
|---|---|
| Relative-date rules with the working shown; home-language explanation with locked facts; phone upload | `noticelens/relative.py`, `noticelens/explain.py`, `server.py` |
| Family profile, local database, inbox for photos and pasted messages | `familydesk/db.py`, `familydesk/intake.py`, `server.py` |
| Paper type (AI checked by evidence), whose paper (rules), forms (fields, tick boxes, pre-fill), report cards, timed events, closures, correction letters | `familydesk/understand.py` |
| One family plan: changed dates, duplicates, clashes, money due, suggested replies | `familydesk/week.py` |
| Answers to the school: 7 reply types, tap-to-answer questions, templates, locked translation of the parent's note (numbers, safety words, weekdays), three checks, back-translation | `familydesk/replies.py` |
| Five-page interface in 5 languages, read-aloud weekly summary, calendar export | `static/` |
| The fictional Garcia family's week (12 images + 1 message) with expected answers; evaluation | `demo/`, `eval/` |

## Stage 3 (Dec 24 – 25, new work)

Corrections found in review (letter dates, arrival times, a wrong answer key, a check that could not fail), the no-install
browser demo, the pile-to-plan first screen, and "Waiting on the school". Details in `DEVELOPMENT_LOG.md`.
