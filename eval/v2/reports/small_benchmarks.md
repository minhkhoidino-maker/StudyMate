# Small benchmarks (v2 WP21)

Run: `python -m eval.v2.small_benchmarks` (no AI). Every data set below is small and invented or simulated; the section says which.

## A02 Organize — suggested arrows
Data: one hand-made Book of 8 notes (recursion, sorting, Big O, stack, one unrelated matrix note) and the 8 arrows a student would draw.

| Suggested | Correct | Precision | Recall | Groups | Layout | Overlaps | Crossings |
|---|---|---|---|---|---|---|---|
| 2 | 2 | 1.00 | 0.25 | 0 | layered | 0 | 0 |

Limitations: word overlap only — two notes about one idea in different words are not joined; at most 3 arrows per note, so a hub note ("Recursion") loses arrows.

## A06 Task ↔ Book link
Data: 12 hand-written task sentences (VI/EN), 9 about one of 3 Books, 3 about none.

| Linked right | Linked wrong | Left unlinked (should link) | Rightly unlinked |
|---|---|---|---|
| 3 / 9 | 0 | 6 | 3 / 3 |

Limitations: short sentences ("Học bài") carry nothing to link; a task whose words appear in no note stays unlinked until a note with them is added (the retry).

## A12 Lecture order
Data: 200 simulated Books of 5–12 assets with random prerequisite arrows, 30 % with a cycle added.

| Arrows kept in order | Arrows broken to end a cycle |
|---|---|
| 1006 / 1006 | 91 |

Limitations: this checks the rule (prerequisites first), not whether students learn better with the order; units, lessons and gap filling are not measured here.

## A14 Quiz game — FSRS spacing and the picker
Data: 100 simulated learners per policy, 60 days, one card each, invented forgetting (power law, stability grows after a right answer).

| Policy | Reviews | Recalled at review |
|---|---|---|
| fsrs | 425 | 0.88 |
| every 2 days | 3000 | 0.98 |

Picker: a session of 15 from 40 questions of 3 Courses took {1: 7, 0: 4, 2: 4} per Course.

Limitations: the simulated memory is invented, not fitted to students; the default FSRS-4.5 weights are not tuned on StudyMate answers.

## A19 Asset search — MMR
Data: 5 hand-made passages, 3 of them the same sentence (a copied note).

| Ranking | Top 3 | Different passages in the top 3 |
|---|---|---|
| by score | [1, 2, 3] | 1 |
| MMR (λ 0.7) | [1, 5, 4] | 3 |

Limitations: keyword search only with the stub (no embeddings); λ is the answer sheet's starting value; no student questions were labelled yet.

## A22 Study time
Data: hand-made cases with a known answer.

| Case | True minutes | Counted | Measured |
|---|---|---|---|
| timer inside an exam | 60 | 60 | 60 |
| mission next to a timer | 60 | 60 | 30 |
| two missions overlapping | 60 | 60 | 0 |

A 4-hour exam counts 180 min (cap 180); a 20-min gap without answers leaves 10 min of 30.

Limitations: no diary of real study time to compare with yet; study away from the app is only seen when the focus timer runs.

## A23 Notification timing
Data: one simulated student, 60 days, who opens reminders 60 % of the time at 20:00, 30 % at 13:00 and 15 % at other hours.

| Policy | Expected open rate |
|---|---|
| random hour of the window | 0.19 |
| Thompson sampling (60 days) | 0.21 |

Hours chosen in the last 20 days: {9: 1, 13: 9, 15: 1, 11: 1, 20: 1, 17: 1, 10: 1, 19: 2, 7: 1, 14: 1, 16: 1}.

Limitations: one invented student; with few reminders a day the belief learns slowly.
