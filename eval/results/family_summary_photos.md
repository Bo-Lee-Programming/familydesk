# FamilyDesk evaluation

Model `qwen3-vl:2b-instruct-q4_K_M` (local, Ollama), demo today = 2026-11-22.

## A. The Garcia family's week, end to end (3 independent runs)

| Check | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Paper type right (10 readable papers of the answer key) | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) |
| …of which keywords overruled the AI | 4 | 4 | 4 |
| Right child (10 papers + 1 pasted message) | 11/11 (100%) | 11/11 (100%) | 11/11 (100%) |
| Expected to-dos found (date + errand) | 6/6 (100%) | 6/6 (100%) | 6/6 (100%) |
| Expected timed events found (date + time) | 4/4 (100%) | 4/4 (100%) | 4/4 (100%) |
| Changed deadline detected (Dec 1 → Dec 2) | ✓ | ✓ | ✓ |
| Pasted reminder merged as duplicate | ✓ | ✓ | ✓ |
| Letter dates right (10 dated papers) | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) |
| Asks "Is Daniel in the band?" before recommending a conference time | ✓ | ✓ | ✓ |
| …if yes: 3:30, 4:00 and 4:30 all clash, recommends "none of these times works" | ✓ | ✓ | ✓ |
| …if no: 3:30 is free and recommended | ✓ | ✓ | ✓ |
| "None of these times works" letter: every date and time is on the school's paper | ✓ | ✓ | ✓ |
| …and every line came back in Spanish | ✓ | ✓ | ✓ |
| Clash count = clash cards shown | ✓ | ✓ | ✓ |
| "Right to an interpreter" shown as optional | ✓ | ✓ | ✓ |
| The replaced date (Dec 1) is no longer a to-do | ✓ | ✓ | ✓ |
| Money due = $20.50 | ✓ $20.5 | ✓ $20.5 | ✓ $20.5 |
| School closures (Nov 26, 27) | 11-26, 11-27 | 11-26, 11-27 | 11-26, 11-27 |
| Blurry photo stopped before AI | ✓ | ✓ | ✓ |
| Replies suggested (6 expected kinds) | ✓ | ✓ | ✓ |
| Report card scores read right | ✓ | ✓ | ✓ |
| Form fields found (5) | ✓ | ✓ | ✓ |
| Newsletter: retake Dec 3 + science fair Dec 11 | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |
| Newsletter: right child + PTA Dec 8 6:30 pm | ✓ ✓ | ✓ ✓ | ✓ ✓ |
| Message naming no child → "whose paper?" | ✓ | ✓ | ✓ |
| Deadline already past → late note offered | ✓ | ✓ | ✓ |
| Times the local AI did not answer and the paper was tried again | 0 | 0 | 0 |
| Seconds for all 12 papers | 527.0 | 59.8 | 53.0 |
