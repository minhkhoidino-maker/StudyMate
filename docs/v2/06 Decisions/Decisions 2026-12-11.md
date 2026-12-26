---
tags: [plan, decisions]
date: 2026-12-11
---
# Decisions of 2026-12-11 (lead, in the planning session)

> [!info] What this note is
> On 2026-12-11 Claude re-checked the whole vault against itself and against the code, and asked the lead about every conflict still open. These are the lead's answers. Each one is also written into the note it changes. **Do not reopen them.**

## Time and team
| # | Question | Decision |
|---|---|---|
| D1 | Deadline | The v2 backend must be **finished before 22:00 on 2026-12-12**. "No fixed deadline" in [[Build order]] no longer holds |
| D2 | How Khôi and Khoa work | **Relay, one at a time**: only one person's AI works at any moment; at least **5 transfers**. Every transfer goes through the **beacon** in the repo (`docs/v2/BEACON.md`) |
| D3 | Running out of tokens | Every AI session follows `docs/v2/INSTRUCTIONS.md`: small checkpoints (commit + push + beacon), so the next AI can continue exactly where the last stopped |
| D4 | Branches | One **integration branch `v2`** (from `main`). No PR per use case; one final PR `v2` → `main`. Amends `AGENTS.md` §8 through ADR 0020 |
| D5 | Other members (Phong, Quan, Hà) | Not part of this plan; the lead decides later |
| D6 | Old React frontend | **Frozen**: not updated or tested while the backend changes. Removed together with the new UI |

## Rules and AI
| # | Question | Decision |
|---|---|---|
| D7 | AI referee: every result or only low confidence? (contradiction between [[AI checking of algorithm results]] and [[A17 AI referee]] "Runs when") | **Only results with low confidence** go to AI. The win-rate table still measures when AI helps |
| D8 | Background jobs vs ADR 0005 | **Lazy, on the next request**: due jobs (next Quiz session, weekly replan, trash purge, lecture rebuild, unlinked-task retry, 20:00 reminder) run when the user next calls the API. No worker, no new infrastructure |
| D9 | AI key | **Team Claude key** in each developer's `.env` (never committed). Haiku 5.5 quick jobs, Sonnet 5.5 long writing; Gemini + `stub` as fallback |
| D10 | Butler with No-AI mode, no key or no quota | **Butler fully off** — greyed out "Needs AI", like Claude out of tokens. Every page still works by hand. The offline intent classifier of [[A20 Butler commands]] is **dropped**; with AI on, the own-words confirmation is read by AI. *Replaces* "rule commands still work without AI" in [[Chat module]] and [[AI checking of algorithm results]] |
| D11 | Offline ML models | Presented to the teacher **openly as small offline ML** (no LLM, no internet). After D10 the only one is OCR |
| D12 | Local OCR engine | **Best results, size does not matter**: PaddleOCR (PP-OCR detection + PP-Structure layout) + **VietOCR** for Vietnamese recognition, OpenCV for boxes/arrows. If PaddleOCR will not install on a machine, RapidOCR (same models through ONNX) is the fallback. The full 3-engine benchmark is skipped; a small check on sample images is kept |

## Sharing
| # | Question | Decision |
|---|---|---|
| D13 | Sharing vs ADR 0015 (shared library dropped on 26 Nov) | **Keep sharing, both steps are a must**: roles + invites + soft lock per asset with live push, **and** CRDT live merge for Text boxes. Nothing waits. ADR 0020 records that ADR 0015's reason (shared files nobody owns) does not apply: a shared Book always has an owner |

## Approvals (lead)
| # | Item | Decision |
|---|---|---|
| D14 | One ADR "StudyMate v2" (ADR 0020) | **Approved**, including: ~20 frozen tests and ~32 refusal eval cases may change; each change listed in the LOGBOOK |
| D15 | [[A22 Study time counting]], Today tab layout ([[Scheduling algorithm#Today tab layout]]), R36 | **Approved** |
| D16 | Milestone feedback loop ([[A04 Star milestones]], [[A18 Progress aggregation]]) | **Approved**: low day → one 20:00 reminder; 2 low weeks → next week's load × 0.85; 2 excellent weeks → × 1.10; assets get a **needs review** flag |
| D17 | Gaps in the database list | **Approved**: Claude adds Lecture, LectureUnit, LectureLesson, QuizSession, Question ↔ asset link and FSRS review-card tables; **topic = the source asset** (grouped up to Book and Course) |

## Added later the same day
| # | Question | Decision |
|---|---|---|
| D18 | The vault says importing the class timetable also creates its Courses, but the code has no timetable import | **Build it in WP12**: CSV or form → class slots + the Courses they name |
| D19 | [[A21 Effort checks]]: an asset that does not fit its Book's topic | **A note only** (`off_topic`); its stars stay, because a genuinely new topic looks the same |
| D20 | `best_streak`, `GET /dashboard/next`, `POST /plans/{id}/accept` and the two frozen tests that use them (`test_frozen_archived_courses.py`, `test_frozen_chat_action_cards.py`) | **Kept until WP20**, removed with the other removals there |
| D21 | Should the first plan appear without the button? | **Yes**: the first task (or Book with work) makes the first plan; every later change replans on its own |
| D22 | Rule breaking makes days of up to 8 h without asking first ([[Scheduling algorithm]] R11 / R52) | **OK as the spec says**: the student is told what was broken and can refuse it |
| D23 | Graded work is allowed, but the frozen `test_frozen_private_chat.py` expects it declined (not in ADR 0020's list) | **Allowed to change**: that case now expects a `graded_work` event (kind and rule only, never the text); cheating while an exam is running stays declined |
| D24 | WP20 removal list (backend): 1 coins / wallet / shop / boosts / skins, 2 answer-streak bonus + `best_streak`, 3 `GET /dashboard/next` + plan accept, 4 guest + demo accounts, 5 the Library (Library-only files dropped, not migrated; the `files` table stays for Books), 6 chat lesson mode (→ Lecture), 7 CHT-10/11/12, 8 old chat confirm cards + plan preview | **Approved all 1–8** (2026-12-12 00:40); frozen tests only per ADR 0020 and D20; also fix Phong's `test_create_and_delete_session` to use local time |
| D25 | The Library: remove it all (7 frozen tests outside ADR 0020 break) or only its features? | **Only its features** (folders, Library search); the file engine stays under exams and chat; no student file is deleted |
| D26 | Chat lesson mode: `test_frozen_chatfix_attachments.py` (not in ADR 0020) expects a chat lesson from an attached file | **Allowed to change**: chat file lessons, cram drills and unit quiz go (Lecture has them); guided solving and the Lesson view stay for "answer or learn?" |

## Still open
- The visual style, UI library, how page settings open and what replaces the mascot — waiting for the UI/UX team ([[Open questions]]).
- Handwritten exam photo answers stay AI only (the exception in [[Conflicts check]] #13 is unchanged).
