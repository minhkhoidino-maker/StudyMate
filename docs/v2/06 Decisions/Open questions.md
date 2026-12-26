---
tags: [plan, open]
updated: 2026-12-10
---
# Open questions and remaining work

> [!important] Executing Claude
> Ask the lead about these **before** working on the part they touch. Tick each one off and write the answer into the note it belongs to. Settled conflicts are in [[Conflicts check]] — do not reopen them. Conflicts with today's code are in [[Conflicts with current code]].

On 2026-12-10 the answer sheet [[Answer sheet decisions]] settled almost every open item; each answer is written into its note.

## 1. Waiting for the UI/UX design team
Nothing should be built for these until the UI/UX design is finished. Claude's proposals are kept in [[Q4 Workplace]].
- [ ] **Visual style** of the whole site ([[Q4 Workplace]]).
- [ ] **UI library** for the whiteboard, assets and screens ([[Q4 Workplace]]).
- [ ] **How a page's settings open** ([[Q4 Workplace#Settings on every page]]).
- [ ] **What replaces the mascot** on sign-in, landing and other pages ([[Removed features]]).

## 2. Accepted on the answer sheet — approved by the lead on 2026-12-11 ([[Decisions 2026-12-11]] D15)
These were the lead's to describe; Claude proposed, the answer sheet accepted, and the lead still reviews them.
- [x] **Hours studied** → [[A22 Study time counting]].
- [x] **Today tab overall layout** → [[Scheduling algorithm#Today tab layout]].
- [x] **"Follow the user's intent"** when rules are broken → R36 in [[Scheduling algorithm]].

## 3. New questions for the lead
- [x] *(approved 2026-12-11, [[Decisions 2026-12-11]] D14)* **One ADR "StudyMate v2"** to approve the conflicts with today's rules, ADRs, frozen tests and benchmark cases ([[Conflicts with current code]]).
- [x] *(2026-12-11: unchanged — photo answers stay AI only)* **Handwritten exam answers**: if VietOCR reads handwriting well in the benchmark, drop the approved exception "exam photo answers are AI only" ([[Conflicts check]] #13, [[A03 OCR and image understanding]])?
- [x] *(2026-12-11: present openly as offline ML, [[Decisions 2026-12-11]] D11)* **Small offline ML models** (PaddleOCR, PP-Structure, VietOCR, fastText) are not LLMs and need no internet, but they are machine learning: present them as such to the teacher? ([[A03 OCR and image understanding]], [[A20 Butler commands]])
- [x] *(approved 2026-12-11, [[Decisions 2026-12-11]] D16)* **Milestone feedback loop** (logic review, asked for in the team meeting): a low day gets one reminder at 20:00; two low weeks → next week's load × 0.85, two excellent weeks → × 1.10; assets get a **needs review** flag ([[A04 Star milestones#Feedback loop — milestones change what happens next]], [[A18 Progress aggregation]], [[System logic]] flow 4).
- [x] *(approved 2026-12-11 with the added tables, [[Decisions 2026-12-11]] D17)* **Runs and storage tables** in every algorithm note: the table names are a proposal until the `schema:` PR ([[System logic]]).

## 4. To benchmark before any number is fixed
Every number in the algorithm notes is a **starting value** (answer sheet, 2026-12-10); its benchmark fixes it ([[Benchmark plan]], [[AI instruction]]). The ones that matter most:
- [ ] OCR engines (Tesseract, PaddleOCR, PaddleOCR + VietOCR) and give-up thresholds; OpenCV shape detection on hand-drawn diagrams ([[A03 OCR and image understanding]]).
- [ ] Measurement constants: reading speed, weights, time factors ([[A01 Asset measurement]]).
- [ ] Mean-of-10 vs Elo vs BKT for weak topics ([[A08 Weak-point detection]]); FSRS retention ([[A14 Question picker]]).
- [ ] Effort and luck thresholds: real-word share, duplicate similarity, typing speed, rapid-guess cutoff ([[A21 Effort and luck checks]]).
- [ ] Butler: rules vs rules + classifier vs rules + classifier + AI; suggestion triggers ([[A20 Butler commands]]).
- [ ] AI referee margin and "same result" tolerances ([[A17 AI referee]]).
- [ ] Star numbers and milestones with the persona simulation ([[A15 Star rewards]], [[A04 Star milestones]]); rating-blend weights ([[A10 Rating blend]]).

## 5. Already answered
- [x] [[Algorithms]] item 1 "4 steps" → length, difficulty, complexity, completion time.
- [x] **Settings on every page** → the overall page keeps only account-wide settings; notifications in one place.
- [x] **Answer sheet (2026-12-10)**, each written into its note:
  - page settings contents and the notification-settings place ([[Q4 Workplace]]);
  - more Book card details ([[Book]]); asset from the schedule and other asset sources ([[Asset]]); more special file kinds ([[Q1 Information]]);
  - extra Weekly items ([[Q3 Progress]], [[A18 Progress aggregation]]); Quiz game name and feel ([[Quiz game]]);
  - more schedule rules, deadline-risk formula, rule-breaking order and caps ([[Scheduling algorithm]], [[A05 Scheduling]]);
  - star actions, numbers, milestones and labels ([[Star]], [[A15 Star rewards]], [[A04 Star milestones]]); blend weights ([[Measurements]], [[A10 Rating blend]]);
  - database design ([[Q3 Progress]]); OCR engines ([[A03 OCR and image understanding]]); live co-editing in two steps ([[Book]]); Claude models ([[AI usage (API key)]]);
  - missing algorithms → [[A22 Study time counting]], [[A23 Notification timing]], plus upgrades in A03, A07, A08, A09, A14, A19, A20;
  - No-AI mode for AI-only features ([[AI checking of algorithm results]]);
  - all algorithm notes approved; flash card `last_result` removed ([[Asset]]); notes stay in English.
- [x] Every other question asked on 2026-12-10 is answered and written into its note; conflicts are listed in [[Conflicts check]].
