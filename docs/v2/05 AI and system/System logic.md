---
tags: [plan, algorithm, report]
date: 2026-12-10
---
# System logic — how the algorithms work together, step by step

> [!info] What this note is
> The team meeting (2026-12-10) asked for the system's logic written for the report: **for each step, what data is taken, what the algorithm does, what comes out, and whether it goes to another algorithm or straight to the screen.** This note tells it as **6 flows**. Details of each algorithm are in its own note ([[Algorithms]]); every algorithm note now has a **Runs and storage** table (when it runs, what it reads, where its result lives). The full data table is [[Data flow map]].
>
> Items marked *(proposal)* came from the logic review and wait for the lead's review.

## The big picture
```mermaid
flowchart LR
    IN[User gives: files, images, tasks, free time, ratings] --> F1[1 · File to Book]
    F1 --> F2[2 · Difficulty → exam → stats]
    F2 --> F3[3 · Answers → weak points → schedule]
    F3 --> F4[4 · Stars → milestones → back to plan and assets]
    F4 --> F3
    F5[5 · Butler: global entry point] -.calls.-> F1
    F5 -.calls.-> F2
    F5 -.calls.-> F3
    F5 -.reads.-> F4
    F6[6 · AI referee: checks low-confidence results] -.checks.-> F1
    F6 -.checks.-> F2
    F6 -.checks.-> F3
```
**Algorithms do the work; AI only checks or fills what the algorithms are unsure about** ([[A17 AI referee]]). With AI off (No-AI mode), flows 1–4 still run.

---

## Flow 1 — File to Book (the foundation data)
| Step | Data taken (from) | Algorithm does | Result | Goes to |
|---|---|---|---|---|
| 1 | Uploaded file (PDF, DOCX, PPTX, XLSX…) | [[A13 File to Book conversion]] reads headings, slides, sheets, Q&A patterns; cuts into pieces; picks a format per piece | Book + assets with format, source pages, source order | step 2, 3, 4 |
| 2 | Images inside the file or uploaded alone | [[A03 OCR and image understanding]] reads text (Tesseract / PaddleOCR / VietOCR), boxes and arrows (OpenCV) | text + shapes + `gave_up` flag | back to the asset; to AI only if `gave_up` |
| 3 | Each new asset (Asset table) | [[A01 Asset measurement]] counts length, difficulty, complexity, minutes to learn | 4 numbers + levels 1–5 + confidence | [[A10 Rating blend]], [[A05 Scheduling]], [[A07 Question generation]], [[A15 Star rewards]] |
| 4 | Assets + measurements + user's arrows | [[A02 Organize and connect]] finds related assets, suggests arrows, lays out the whiteboard | arrows (incl. prerequisites), positions, key terms | whiteboard, [[A12 Lecture pattern]], [[A08 Weak-point detection]], [[A19 Chat context retrieval]] |
| 5 | User's own 5-level rating | [[A10 Rating blend]] mixes it with A01's level, learns the user's bias | one agreed level | [[A05 Scheduling]], [[A15 Star rewards]] |

**Runs when:** a file is uploaded; A01 runs again after every edit of an asset.

## Flow 2 — Difficulty → exam → coefficients → difficulty re-rated → stats
This is the loop described in the meeting.

| Step | Data taken (from) | Algorithm does | Result | Goes to |
|---|---|---|---|---|
| 1 | Asset text + difficulty (A01), key terms (A02), weak topics (A08) | [[A07 Question generation]] makes questions by rules (templates, blanks, definitions, PMI distractors), over-generates and ranks | Questions with type, key, source asset, starting difficulty | Exam, Quiz game pool |
| 2 | The exam's questions + user's target level | [[A09 Exam difficulty]] = mean question difficulty × length × time factor → level 1–5, blended by A10 | **exam level, `star_value`** | exam card, [[A15 Star rewards]] |
| 3 | The user's answers + Sure / Not sure / Don't know + time | [[A16 Answer grading]] grades by rules (exact match, key-word coverage) | **credit 0–1** + confidence per answer (AnswerLog) | step 4, 5 |
| 4 | Graded answer + time | [[A21 Effort and luck checks]] | **flags**: rapid guess, maybe luck, don't know + **credit weight** | [[A08 Weak-point detection]], [[A15 Star rewards]], [[A14 Question picker]] |
| 5 | Weighted credits | [[A08 Weak-point detection]] updates BKT mastery per topic and **Elo difficulty per question** | mastery %, **new question difficulty** | back to A09 and A07 (**loop closes**: the next exam is rated with real data; bad questions retired) |
| 6 | Everything above | [[A18 Progress aggregation]] sums | **stats**: questions answered, score per topic, weak/strong lists | Progress page, Dashboard |

## Flow 3 — Answers → weak points → schedule
| Step | Data taken (from) | Algorithm does | Result | Goes to |
|---|---|---|---|---|
| 1 | Mastery per topic (TopicMastery), prerequisite arrows (A02) | [[A08 Weak-point detection]] marks topics weak, prerequisite first | weak list, review missions | [[A05 Scheduling]], [[A14 Question picker]], [[A07 Question generation]], [[A12 Lecture pattern]] |
| 2 | Tasks, Books, free time, measurements, weak list, habit profile | [[A05 Scheduling]] fills free slots, mixes subjects, keeps 20 % spare, breaks rules only when a deadline is at risk | StudySessions (missions) + **deadline-risk coefficient** + rules broken | Schedule page, [[A22 Study time counting]], [[A23 Notification timing]] |
| 3 | Task text | [[A06 Task understanding]] links tasks to Books/assets, guesses effort | link + effort or `unlinked` | [[A05 Scheduling]] |
| 4 | Quiz game: weak list, forgetting curve, difficulty | [[A14 Question picker]] picks the next question (FSRS + "just hard enough") | the next question | flow 2 step 3 |
| 5 | Missions done / missed, timer, exam times | [[A22 Study time counting]] | minutes studied per day (StudyTimeEvent) | [[A18 Progress aggregation]], [[A01 Asset measurement]] (personal time calibration) |
| 6 | Reminders to send + which hours the user opens them | [[A23 Notification timing]] (Thompson sampling) | when to remind, bundled | notification bell |

## Flow 4 — Stars → milestones → Daily / Weekly → back to plan and assets
| Step | Data taken (from) | Algorithm does | Result | Goes to |
|---|---|---|---|---|
| 1 | Measurements, blended levels, credits, missions done, exam `star_value`, effort factor | [[A15 Star rewards]] gives stars in proportion to real learning | StarEvent rows (never taken back) | step 2, 3 |
| 2 | Star events of the last 28 days | [[A04 Star milestones]] learns thresholds from the user's own data (percentiles 25/60/90) | labels: Chưa tập trung / Bình thường / Tốt / Xuất sắc, streak | Daily / Weekly |
| 3 | Stars, answers, minutes, missions, mastery | [[A18 Progress aggregation]] | Daily panel, Weekly summary, **habit profile** | Progress page, Dashboard, [[A05 Scheduling]] |
| 4 *(proposal)* | Today's label at 20:00 | A04 → [[A23 Notification timing]] | one gentle reminder | user |
| 5 *(proposal)* | Two weeks' labels | A04 → [[A05 Scheduling]] | next week's load × 0.85 (2 low weeks) or × 1.10 (2 excellent weeks, plan kept) | Schedule page |
| 6 *(proposal)* | Weekly summary per asset | A18 → assets | `last_studied_at`, **needs review** flag | asset card, [[A05 Scheduling]] (review mission), [[A14 Question picker]] |

So milestones are not only a label: **they change the plan, the reminders and the assets** — the loop asked for in the meeting ([[A04 Star milestones#Feedback loop — milestones change what happens next]]).

## Flow 5 — The butler (global chat)
The butler is one box on **every page** ([[Chat module]]) — a global entry point instead of a main chat page.

| Step | Data taken (from) | Algorithm does | Result | Goes to |
|---|---|---|---|---|
| 1 | Message + page + selection | [[A20 Butler commands]] understands the command (offline intent classifier, then AI if unsure) | a plan of actions in plain words | user confirms in own words |
| 2 | The confirmed plan | runs each action **through the normal algorithms**: [[A05 Scheduling]], [[A06 Task understanding]], [[A07 Question generation]], [[A12 Lecture pattern]], [[A13 File to Book conversion]], [[A14 Question picker]] | live edits + undo log (ButlerAction) | the pages |
| 3 | Questions about the user's Books | [[A19 Chat context retrieval]] (BM25 + MMR) picks passages | passages with citations | AI writes the answer |
| 4 | "What now? / what am I weak at? / how was my week?" | reads [[A05 Scheduling]], [[A08 Weak-point detection]], [[A18 Progress aggregation]] | an answer from real numbers | butler box |

## Flow 6 — AI referee
| Step | Data taken (from) | Algorithm does | Result | Goes to |
|---|---|---|---|---|
| 1 | Any algorithm result with **low confidence** | [[A17 AI referee]] asks AI for its version | two candidates | step 2 |
| 2 | Both candidates | measurable checks decide (not AI's opinion) | kept result + RefereeLog | back to the caller's table; **win-rate table** per algorithm × confidence |

---

## Coefficients: what is computed and where it goes
| Coefficient | Computed by | Used by |
|---|---|---|
| Asset `difficulty`, `complexity`, `completion_minutes`, `confidence` | [[A01 Asset measurement]] | A10, A05, A07, A09, A12, A15, A17 |
| Blended level, user bias | [[A10 Rating blend]] | A05, A09, A15 |
| Question difficulty (Elo), mastery % (BKT) | [[A08 Weak-point detection]] | A09, A14, A07, A05, A21 |
| Exam level, `star_value` | [[A09 Exam difficulty]] | A15, exam card |
| Credit 0–1, credit weight, luck flags, `effort_factor` | [[A16 Answer grading]], [[A21 Effort and luck checks]] | A08, A14, A15 |
| Deadline-risk coefficient | [[A05 Scheduling]] | rule breaking, A23 |
| Milestone thresholds | [[A04 Star milestones]] | A18, A05, A23 |
| Hour-slot open rates | [[A23 Notification timing]] | itself, A18 habit profile |

**Parameters** (weights and thresholds inside each algorithm, about 110 in all) are **starting values**. A few learn from each user's own data while the app runs — personal time factor (A01), user bias (A10), mastery and question difficulty (A08), milestone thresholds (A04), spacing state (A14), hour-slot beliefs (A23). The rest are fixed and tuned with the [[Benchmark plan]].
