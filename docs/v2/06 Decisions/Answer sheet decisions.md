---
tags: [plan, decisions]
date: 2026-12-10
---
# Answer sheet decisions (2026-12-10)

> [!info] What this note is
> On 2026-12-10 Khoa answered a 31-question sheet that closed the remaining items of [[Open questions]]. Each question had a proposal by Claude; **an empty answer meant "accepted"**. This note lists every decision and **where it was written**. Callouts marked "Decided (2026-12-10, answer sheet)" in other notes point here.
> - **Waiting for the UI/UX design team**: questions 1, 2, 5, 7.
> - **Claude's proposals for the lead's own items, waiting for the lead's review**: questions 3, 4, 6.
> - Everything else: **accepted**.

## A. Items that were the lead's to describe
| #   | Item                           | Decision                                                                                                                                                                             | Written in                                                         |
| --- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ |
| 1   | Visual style                   | **Waits for the UI/UX team.** Proposal on record: warm orange/cream bookshelf style of the v3/v4 dashboard mock-ups (replaces the penguin theme, ADR 0017)                           | [[Q4 Workplace]]                                                            |
| 2   | UI library                     | **Waits for the UI/UX team.** Proposal on record: React Flow for the whiteboard and graph view; keep today's own components                                                          | [[Q4 Workplace]]                                                            |
| 3   | Hours studied                  | Focus timer; done mission = planned length, partial = 50 %; exam / Quiz game from start to submit (max 3 h, idle > 10 min cut); no double counting — *waiting for the lead's review* | [[A22 Study time counting]], [[Q3 Progress]], [[A18 Progress aggregation]] |
| 4   | Today tab layout               | Summary bar, items due today pinned, one timeline by hour, finished missions greyed out, one column on phones — *waiting for the lead's review*                                      | [[Scheduling algorithm#Today tab layout]]                          |
| 5   | How a page's settings open     | **Waits for the visual style.** Proposal: panel sliding in from the right, bottom sheet on phones                                                                                    | [[Q4 Workplace]]                                                            |
| 6   | R36 "follow the user's intent" | The user can refuse one broken rule and the planner tries the next level; hand-dragged sessions stay — *waiting for the lead's review*                                               | [[Scheduling algorithm]] R36, [[A05 Scheduling]]                   |
| 7   | What replaces the mascot       | **Waits for the visual style.** Proposal: StudyMate wordmark + bookshelf illustration                                                                                                | [[Q4 Workplace]]                                                            |

## B. Content and pages
| # | Item | Decision | Written in |
|---|---|---|---|
| 8 | Settings of each page | Schedule, Book, Exam, Quiz game, Progress, Dashboard contents listed; No-AI switch on the account page | [[Q4 Workplace]] |
| 9 | Notification settings | A gear inside the notification bell's pop-up | [[Q4 Workplace]] |
| 10 | Book card | + study time left, stars earned, linked tasks, % studied, scheduled or not, member avatars when shared | [[Book]] |
| 11 | Asset from the schedule, other sources | "Session note" button after a mission → Text box asset; web link → Links asset; Anki/Quizlet CSV → Flash cards | [[Asset]] |
| 12 | Special file kinds | + .txt, .csv, .odt, .odp, .ipynb | [[Q1 Information]], [[A13 File to Book conversion]] |
| 13 | Weekly items | Stars per day, change vs last week, top 3 weak topics, Books flagged, plan keep rate | [[Q3 Progress]], [[A18 Progress aggregation]] |
| 14 | Quiz game | Name **"Luyện liên tục" (Endless Quiz)**; no lives, optional timer (off), extra "3 wrong and it stops" mode, summary after each session | [[Quiz game]] |

## C. Scheduling
| # | Item | Decision | Written in |
|---|---|---|---|
| 15 | Claude's rules | R14, R22, R24, R33 (targets every 25 %), R55, R57 accepted | [[Scheduling algorithm]] |
| 16 | Rule breaking | Risk = minutes left ÷ usable minutes; 8 levels from spare room to rest days; caps 8 h/day, breaks ≥ 5 min, non-stop ≤ 150 min | [[A05 Scheduling#Deadline check and rule breaking]], [[Scheduling algorithm]] R51–R52 |
| 17 | Other numbers | Non-stop 120 → 20-min break (R13), spare room 20 % (R34), weak-topic review within 3 days (R39), weekly factors from the benchmark (R40) | [[Scheduling algorithm]] |

## D. Stars and measurement
| # | Item | Decision | Written in |
|---|---|---|---|
| 18 | Star numbers | Reward table accepted as starting values | [[A15 Star rewards]] |
| 19 | New star action | A topic leaves the weak list → 3 stars (`WEAK_CLEARED`) | [[Star]], [[A15 Star rewards]] |
| 20 | Milestones | Percentiles 25 / 60 / 90; labels Chưa tập trung / Bình thường / Tốt / Xuất sắc; "Bình thường" needs one real learning action | [[Star]], [[A04 Star milestones]] |
| 21 | Blend weights | Start 1 : 1, benchmark fixes them | [[Measurements]], [[A10 Rating blend]] |

## E. System
| # | Item | Decision | Written in |
|---|---|---|---|
| 22 | Database | Book, BookMember, Asset, AssetVersion, AssetLink, `deleted_at` trash, StarEvent, AnswerLog, TopicMastery, RefereeLog, ButlerAction, StudyTimeEvent — via `schema:` PRs | [[Q3 Progress]] |
| 23 | Local OCR | Benchmark Tesseract, PaddleOCR, PaddleOCR + VietOCR; prefer `pip`; ask before installing | [[A03 OCR and image understanding]] |
| 24 | Live co-editing | Two steps: soft lock per asset, then CRDT merge (Yjs + `pycrdt-websocket`) for Text boxes | [[Book]], [[Build order]] |
| 25 | Claude as main AI | `src/ai/anthropic.py` behind `llm.py`; Haiku 5.5 for quick jobs, Sonnet 5.5 for long writing; Gemini + stub as fallback | [[AI usage (API key)]] |
| 26 | Missing algorithms | New [[A22 Study time counting]] and [[A23 Notification timing]] (Thompson sampling) | [[Algorithms]] |

## F. General
| # | Item | Decision | Written in |
|---|---|---|---|
| 27 | Numbers in algorithm notes | All are starting values, fixed by benchmarks | [[Open questions]], [[Algorithms]] |
| 28 | Algorithm status | All algorithm notes `approved` | `Algorithms/` |
| 29 | Flash card `last_result` | Removed; results live in the answer log | [[Asset]] |
| 30 | Conflicts with today's code | New note for the lead + one ADR "StudyMate v2" proposed | [[Conflicts with current code]] |
| 31 | Vault language | Notes stay in English | — |
| — | No-AI mode | AI-only features stay visible but greyed out ("Needs AI"); lectures still ordered by the algorithm | [[AI checking of algorithm results]] |

## G. Algorithm upgrades (from the team's research, 05–06 Dec)
| Upgrade | Where |
|---|---|
| VietOCR (Vietnamese text and handwriting), PP-Structure (layout and tables), OpenCV (boxes, lines, arrows) | [[A03 OCR and image understanding]] |
| Templates with variables, over-generate and rank, PMI distractors | [[A07 Question generation]] |
| BKT (% mastered) + prerequisite graph | [[A08 Weak-point detection]] |
| Feature-based Elo for new questions | [[A09 Exam difficulty]] |
| FSRS from the start | [[A14 Question picker]] |
| MMR re-ranking | [[A19 Chat context retrieval]] |
| Offline intent classifier (fastText / Naive Bayes), submodular summaries | [[A20 Butler commands]] |
| Thompson sampling for reminders | [[A23 Notification timing]] |

Left out on purpose: CP-SAT (the planner is extended, not rewritten), ILP exam assembly, full IRT, HLR (FSRS covers it), underthesea (GPL, heavy), Duckling (separate Haskell server), Prompt Guard (injection only matters with an LLM; existing rules stay), Powergrading (needs a whole class on one exam).
