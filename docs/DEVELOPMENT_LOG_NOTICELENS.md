# Development log: AI-assisted development and how it was checked

NoticeLens was written with the help of an AI coding assistant (Claude Code). Every contribution below was checked
against a known result before it was kept. This log covers the rubric's A4 item; the AI inside the finished product is
described in the README.

| Date (PST) | AI contribution | How it was checked | What the check found | Decision |
|---|---|---|---|---|
| Nov 8 | Synthetic test set generator (`testset/build.py`, 28 notices, 43 answers) | The generator asserts every answer's quote is an exact substring of the notice text; every image was opened and looked at | A shading effect left a hard edge; one notice (clinic letter) was missing an answer ("bring the health form to the visit") | Kept after fixing both |
| Nov 8 | Quote check + date rules (`noticelens/verify.py`) | Ran the checker on the answer key itself (a "perfect model") | 43/43 answers verified, 0 wrongly rejected | Kept |
| Nov 9 | Scoring script for the model comparison | Read every false positive / negative by hand | Scoring was "first match wins", and a model splitting one task into two was counted as an error | Changed to best-match pairing and split-aware scoring; old version kept for transparency |
| Nov 21 | Relative-date rules (`noticelens/relative.py`) | Fed every relative-date answer in the test set through the rules | 6/6 dates right ("within 10 days of the letter", "second Tuesday after", "48 hours before the appointment", "before Monday morning", "the visit day", "that day") | Kept |
| Nov 21 | Same test, side effect | The test printed a regression on a clinic bill | The date parser read "30 Nov 2026" as Nov 20 (it took "20" from the year). Pre-existing bug | Fixed (`(?!\d)` after the day) and re-tested |
| Nov 21 | Home-language explanation, first design: all items in one JSON request | Ran 11 sentences × 4 languages and read every output | The 2B model often returned the English unchanged inside the JSON; only 28/44 passed the checks, and the check did not notice untranslated text | Rejected. Added a "really translated" check and switched to one plain-text request per string: 40/44 passed |
| Nov 21 | Placeholders for numbers | Read the Chinese outputs line by line | One sentence swapped the phone number and "48 hours" (both placeholders present, so the automatic check passed) | Changed placeholders to named ones (`[[PHONE1]]`, `[[HOURS1]]`, `[[DATE1]]`, `[[MONEY1]]`); the key facts are also shown separately, filled by code |
| Nov 21 | Mobile layout | Screenshot at phone width | Headless browser screenshot looked cut off; checked at a real 375 px viewport: no element wider than the screen | Kept; the first screenshot was a tool artifact |
| Nov 21 | Error message when Ollama replies "model not found" | Triggered it (the model had been removed from the PC) | It was reported as "local AI not running", which sends the user the wrong way | Added a separate "model isn't installed — run `ollama pull …`" message |
| Nov 21 | First full end-to-end evaluation | Read every record behind a surprising number | (1) Two photos hit the 600 s timeout while another program held the GPU — not real misses; (2) on a dental reminder and an election letter the model said "not a notice" and the app believed it, showing an error instead of the letter; (3) 12 Vietnamese translations were wrongly judged "not translated" because the check only counted plain a–z words, so loanwords like "online" dominated | (1) Timeout cut to 180 s and those photos re-run; (2) "not a notice" is now believed only when the text contains no dates; (3) check now counts all words including accented ones. Evaluation re-run; first-run numbers kept in `eval/results/run1_20261121/` |

Reviewer sign-off (team member): ______________________ (fill in after reading this log and re-running `python -I eval/eval_app.py`)
