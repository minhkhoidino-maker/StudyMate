# Use cases (index)

Source: "StudyMate Web App Spec" (Oct 25, 2026, @Khôi). This file is the machine-readable version
for the team. **IDs are permanent**: reference them in branches, commits, tests and issues.
"Accept" lists the rules a reviewer checks; they are the acceptance criteria.

Audience: every student, primary, middle and high school and university (widened from university
students by the lead on 2026-11-27, [ADR 0018](decisions/0018-teaching-protocols.md)).

Priority: **Must** = MVP by week 5 (course requirements R1–R8). **Should** = weeks 6–8 once Musts
are stable. **Could** = only after evaluation is done; drop freely.

Owners: L = lead (Khôi), M2 = member 2 (Phong), M3 = member 3, M4 = member 4 (Khoa), M5 = member 5,
? = not assigned yet. Names confirmed by the lead on 2026-11-20; the names of member 3 and member 5
are not written here yet. Owner = who is responsible now; who actually built each use case is in
[Build status](#build-status) at the end of this file.

Wk = the course's planned build week (from the spec's build plan), not a logbook week. Course week 3
was the logbook's First week (25–31 Oct), so course week N is logbook week N − 2 (see the week table
at the top of [LOGBOOK.md](../LOGBOOK.md)).

## Global layout (M5)
Left sidebar (bottom tab bar on phones): Dashboard, Chat, Schedule, Exams, Library, Progress;
Settings at the bottom. Top bar: global search (files, exams, chats), notification bell with unread
count, avatar menu (Profile, Settings, Sign out). Floating "Ask StudyMate" button on every page
except Chat opens a side chat panel that sends `page_context` (e.g. `file:7`, `exam:12`).
Light/dark theme, Vietnamese/English UI, responsive (laptop + phone browser).

## 1. Account (ACC)

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| ACC-01 | Create account | Must | 3 | L | Unique valid email; password ≥ 8; confirm matches; bcrypt hash; opens onboarding |
| ACC-02 | Sign in | Must | 3 | L | One generic error "Email or password is incorrect"; lock 5 min after 5 failures; opens Dashboard (or onboarding if not done) |
| ACC-03 | Sign out | Must | 3 | L | Token deleted on server and cookie cleared; back button can't reopen private pages |
| ACC-04 | Stay signed in / expiry | Should | 6 | L | Remember me = 7 days; else 2 h idle; unsaved chat text + exam answers kept locally and restored |
| ACC-05 | Reset password | Should | 7 | L | Link valid 30 min, single use; same message whether email exists or not |
| ACC-06 | Onboarding wizard | Must | 5 | M5+M2 | 4 steps: courses → paint free time → goal (target h/week) → optional upload; each skippable; ≥ 1 course needed before planning; sets `onboarding_done` |
| ACC-07 | Edit profile | Should | 7 | L | Name, school year, study goal; email change needs password |
| ACC-08 | Demo account | Should | 8 | L | "Try the demo" → read-only fictional student with seeded data; reset nightly (`python -m src.seed --demo`) |
| ACC-09 | Google sign-in | Could | – | L | **Deferred (lead, 2026-10-26):** email/password accounts (ACC-01–05) are the sign-in method; Google sign-in may be added later by the team, only after email/password is stable |
| ACC-10 | Export / delete my data | Could | – | L+M3 | ZIP (JSON + files); delete after typing "DELETE"; show what will be removed; removes chunks and logs |
| ACC-11 | Guest account | Should | 3 | L | "Continue as guest" → new private, writable account (name "Guest", random `guest-…@guest.example.com`, unknown password) with sample courses, tasks and weekly free time; onboarding skipped; 7-day cookie; signing out ends it for good; off with `GUEST_ENABLED=false` |
| ACC-12 | Learner level | Should | 9 | L | Added 2026-11-27 ([ADR 0018](decisions/0018-teaching-protocols.md)). Level primary / middle / high / university, inferred by the AI from what the student posts and saved on the account (proposed field `User.learner_level`, needs a `schema:` PR); a chip shows the level and lets the student correct it; the student's correction wins over the AI's guess; prompts use the level for wording, sentence length and examples (Agent 1's framework §3) |

## 2. Dashboard (DSH)

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| DSH-01 | See today's plan | Must | 5 | M2 | Today's sessions in time order (course, task, start–end, status); empty day → "No sessions today" + Generate plan button |
| DSH-02 | Upcoming deadlines | Must | 5 | M2 | Next 7 days, countdown "2 days 4 h", % planned hours done; red when hours left > free hours before deadline, amber when within 25 %, else green |
| DSH-03 | "What should I study now?" | Should | 7 | M2 | Picks next task from plan + deadlines + weak quiz topics, one-line reason; no plan → suggest one; outside free time → say so |
| DSH-04 | Deadline risk alert | Should | 6 | M2 | Banner "OOP Lab 3 is at risk: 4 h needed, 2 h free" + Replan / Ignore; only when planner finds an unmeetable deadline |
| DSH-05 | Quick add | Should | 7 | M2+L | Plain sentence → LLM parse → confirm card (course, type, date, hours) → saved only on confirm; unclear date → one question |
| DSH-06 | Streak + weekly ring | Could | – | M2 | Days in a row with a finished session; ring hours done vs planned; no shaming |

## 3. Chat (CHT)

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| CHT-01 | Ask a study question | Must | 4 | L+M3 | Route retrieval → LLM → answer with source chips; nothing above min score → says so + general answer labelled "not from your files". Since ADR 0010 the files are searched only when attached or named ("trong slide", "my notes"); other questions get a general answer and a "Find … in my files" button |
| CHT-02 | Plan by chat | Must | 5 | L+M2 | Parsed tasks in confirm card → plan preview card → "Add to schedule"; chat never changes schedule without a button press; *2026-11-20: also changes existing tasks and sessions (done, deadline, priority, delete, move, skip) and answers "how much did I study", each through a confirm card, see ADR 0008* |
| CHT-03 | Open a cited source | Must | 4 | M3 | Chip "file.pdf, p. 12" opens Library viewer at that page with passage highlighted; deleted file → "source no longer available" |
| CHT-04 | Clarify a vague request | Must | 5 | L | One question with quick-reply chips (Plan my week / Find material / Explain / Quiz me); max one clarifying question, then best possible answer |
| CHT-05 | Decline or redirect | Must | 5 | L | "Write my lab report", harmful requests and attempts to change the AI's instructions → polite decline with a short reason + offer to explain or schedule; short harmless general question ("What holiday is today?") → brief real answer, not labelled as from files, plus one line back to study when natural; large unrelated task → list what StudyMate can do; all logged as SafetyEvent. *Changed 2026-11-08 ([ADR 0006](decisions/0006-general-questions-carve-out.md)); built 2026-11-20 as route `general` (date/time answered by code)* |
| CHT-06 | Quiz in chat | Should | 6 | M4 | "Quiz me on recursion" → 5 questions one at a time, buttons, instant feedback, score saved; only from user's files |
| CHT-07 | Chat about a file | Should | 6 | M3 | Attached file indexed first ("processing…"); answer cites pages of that file only |
| CHT-08 | Manage conversations | Should | 6 | L | Rename, search, pin, delete, new chat; deleting removes its messages from evaluation logs too |
| CHT-09 | Rate an answer | Should | 6 | M5 | Thumbs up/down; down asks reason (wrong / not_from_files / unclear / unsafe); feeds error taxonomy |
| CHT-10 | Explanation level | Could | – | L | Beginner / Normal / Exam-ready toggle; changes prompt style only, never sources; each level has a pass table in `chat_protocol.md`, checked in code, one rewrite on failure (2026-11-20) |
| CHT-11 | "Why this answer?" panel | Could | – | L | Route, decided_by, sources with scores, checks passed; hideable in Settings |
| CHT-12 | Voice input | Could | – | M5 | Browser speech recognition (vi + en); text editable before send |
| CHT-13 | Suggested prompts | Could | – | M5+M2 | 4 prompts from rules on deadlines, not from the LLM |
| CHT-14 | Guided tutor mode (1-1) | Could | – | L | "Guide me" toggle; AI asks one question at a time and gives hints in steps (hint → partial step → full explanation only after the student tries); graded homework is never solved in full (same policy as CHT-05); cites the user's files when it uses them; *2026-11-20: teacher rules (hints first, check understanding) and the supporter role built without a toggle, see IDEA-004*; *2026-11-21: built as the "Học từng bước" toggle (asks first, one step + one question per turn, the last 6 messages as memory, up to 16 since 2026-11-23, full solution only when asked or after two attempts), see ADR 0009* |
| CHT-17 | Lesson tab in the side chat | Should | 9 | L | Added 2026-11-27 ([ADR 0018](decisions/0018-teaching-protocols.md)). A "lesson" tab in the existing Ask StudyMate panel shows the current lesson's plan as a navigable tree of units with a time estimate each, the terms learned so far with their pages, and the current unit; check-question answers, quiz answers before submit and reference solutions never reach the browser; loading, empty and error states; side panel at 1280 px, bottom sheet at 360 px. Data from a proposed endpoint (`GET /chat/conversations/{id}/lesson`, not in api.md yet) |
| CHT-18 | Need the answer or want to learn? | Should | 9 | L | Added 2026-11-27 (ADR 0018). When code cannot tell whether a task is graded, the AI asks one question with two choices ("I need the answer" / "I want to learn") before answering; graded work is never solved in full whatever the choice (CHT-05, ADR 0009) |
| CHT-19 | Side chat | Should | 10 | L | Added 2026-11-29. A narrow side panel beside the Chat page, like Claude desktop's side chat, to ask an aside while the main chat (often a lesson) stays visible and usable. It reads the main conversation (its last 12 messages and, in a lesson, the current unit and the terms learned so far, as data inside `<main_chat>` tags), answers on its own thread (`ChatSend.side_of` starts it, then it continues with its own `conversation_id`), and never starts or moves a lesson, drill or solve, never uses a lesson try, and never changes data without the normal confirm cards. Safety checks run as for any message. Side chats are hidden from the conversation list, listed with `GET /chat/conversations/{id}/side`, and deleted with their main chat (and exported with the account). UI: a Side chat button in the chat header and an "Ask in side chat" action on each answer (the answer is quoted into the side composer); a panel 320–440 px wide at 768 px and up, a bottom sheet below; new side chat, earlier side chats, "Bring to main chat" (a draft in the main composer, not sent), Esc closes; loading, empty and error states, both languages and themes |

## 4. Schedule (SCH). Main deterministic capability (R2)

The planner always respects deadlines, free time and no overlaps, and **the same input always
gives the same plan.** The exact algorithm is in [planner.md](planner.md).

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| SCH-01 | View calendar | Must | 3 | M2 | Week view default, Day/Month toggle, prev/next; today highlighted; past sessions dimmed; free = light shade, class = grey, sessions = course color, deadlines = red flag |
| SCH-02 | Add task / deadline | Must | 4 | M2 | Course, title, type, deadline (future), est hours 0.5–100 (default by type if empty, see planner.md), priority |
| SCH-03 | Set free time | Must | 4 | M2 | Paint weekly grid; one-off exceptions by date; slots < 30 min ignored by planner; class times can't be marked free |
| SCH-04 | Generate plan | Must | 4 | M2 | Score = urgency × priority × hours left; fills free slots; sessions 30–120 min; none after its deadline; exam buffer day when possible; preview → Accept / Cancel |
| SCH-05 | Plan is impossible | Must | 5 | M2 | Shows each short task + missing hours; options: add free time, lower hours, mark optional; never silently drops work |
| SCH-06 | Mark session done/partial/missed | Must | 5 | M2 | Partial asks minutes; updates task hours_done and Progress |
| SCH-07 | Replan after changes | Must | 5 | M2 | "Plan changed — update?" bar after missed session / new task / edited free time; past + locked sessions never move; before/after diff |
| SCH-08 | Edit / delete task | Must | 5 | M2 | Delete asks confirmation and removes future sessions |
| SCH-09 | Drag a session | Should | 7 | M2 | Rejected with reason if outside free time, overlapping, or after deadline |
| SCH-10 | Lock a session | Should | 6 | M2 | Pin icon; locked sessions don't move on replan and still count toward hours |
| SCH-11 | Why is this session here? | Should | 6 | M2 | Tooltip with `reason` + `score` from the planner |
| SCH-12 | Focus timer | Should | 7 | M2+M5 | Pomodoro 25/5 (adjustable); survives page change; logs actual minutes, asks Done/Continue |
| SCH-13 | Import class timetable | Could | – | M2 | Form or CSV (course, day, start, end, room); bad rows listed, not skipped silently |
| SCH-14 | Export to calendar | Could | – | M2 | .ics of future sessions |

## 5. Exams (EXM)

Every generated question must trace to a page of the user's own files;
questions without a valid `source_chunk_id` are discarded.

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| EXM-01 | Choose sources | Must | 5 | M4+M3 | ≥ 1 Ready source; too little text → warn "not enough content for N questions" (rule: < 150 words per question) |
| EXM-02 | Set options | Must | 5 | M4 | 5–50 questions, types (cards, plus "Full test" = all types), difficulty easy / medium / hard / mixed, time limit 5–180 or untimed; defaults 10 mixed MC untimed |
| EXM-03 | Generate questions | Must | 5 | M4 | Retrieve passages → LLM → checks: exactly one correct option, 4 distinct options, answer supported by source passage, no duplicates; failures regenerated once then dropped; saved as draft |
| EXM-04 | Review / edit questions | Should | 6 | M4 | Edit text/answer, delete, regenerate one; edited → `edited=true`; can't save empty exam |
| EXM-05 | Write own questions | Should | 7 | M4 | Same checks minus the source rule |
| EXM-06 | Take an exam | Must | 5 | M4 | One question at a time, navigator strip, flag, timer; auto-submit at zero; confirm if unanswered |
| EXM-07 | Resume unfinished exam | Should | 6 | M4 | Answers autosave on change; Resume offered; timed exams keep counting (warn before start) |
| EXM-08 | Auto-grade + results | Must | 5 | M4 | MC/TF/fill-in graded by exact rules (fill-in: trim, case-fold, strip Vietnamese diacritics); score %, time, per topic, vs previous attempts |
| EXM-09 | Grade short answers | Should | 6 | M4 | **Rules first** (v1.6): the exact answer, ≥ 85 % of the reference's key words (typos allowed, accents ignored) → full credit, < 20 % → none, no AI call; partial, a negation on one side only or a missing number → LLM + rubric → credit 0/0.5/1 + one-line reason + confidence; confidence < 0.6 → "check yourself" + reference answer; without AI → key-word share, "check yourself". The badge says who graded (rules / AI / key words) |
| EXM-10 | Review mistakes | Must | 5 | M4 | Each question: user answer, correct answer, stored explanation, source chip; no new unsourced text |
| EXM-11 | Retry wrong answers | Should | 7 | M4 | Short shuffled exam of missed questions |
| EXM-12 | Exam history | Should | 6 | M4 | All attempts; weak topics feed DSH-03 and planner |
| EXM-13 | Mock exam before real exam | Could | – | M4+M2 | Proposed 2–3 days before an exam deadline; never auto-added |
| EXM-14 | Flashcards from mistakes | Could | – | M4 | Spaced repetition 1, 3, 7 days; due cards on Dashboard |
| EXM-15 | Create exam from chat | Should | 7 | L+M4 | LLM extracts ExamCreate → defaults filled → editable confirm card → Create; ask only if topic/file missing or unmatched (max one question); out-of-range values flagged, never silently changed |
| EXM-16 | Practice mode | Should | 9 | M4 | From [IDEA-002](ideas.md). Untimed; after each answer: right or wrong, correct answer, explanation, source sentence; a checked answer is locked; draft and unverified questions never show answers on the review page; a question seen in practice and not reported becomes verified |
| EXM-17 | Report a wrong answer | Should | 9 | M4 | Reason (wrong answer / unclear / not in the source); the answer leaves the score; **Chat opens** (v1.6) with the question, both answers and the source file, and a panel above the conversation where the student settles it: the student fixes it ("use my answer" in one click), asks the AI to re-check it against the source passage (proposal only, applied on confirm) or drops the question; a new answer that is not found in the passage needs a second confirm; the AI's first answer is kept |
| EXM-18 | Real exam from verified questions | Should | 9 | M4 | Only verified questions, at least one; question text reworded by the LLM and kept only if it passes the checks (same numbers, same blank, no answer leak, key words kept), else the original; order and options shuffled; timer applies; no feedback until submit |
| EXM-19 | Sure or guess | Could | 9 | M4 | Optional mark per answer; results show sure-right, sure-wrong, guess-right, guess-wrong; sure-wrong questions are listed first as misconceptions |
| EXM-20 | Weak-topic exam | Could | 9 | M4 | One button; topics below 70 % over their last 10 answers; picks sure-wrong, then wrong, then never-answered questions; refuses when there is not enough history |
| EXM-21 | Open the source sentence | Could | 9 | M4+M3 | A small file icon (v1.6; file name and page on hover) opens the file viewer at the sentence of the passage that best matches the question and its answer |
| EXM-22 | Ask why | Could | 9 | M4 | A "Why?" button under every checked answer opens a panel in place: an explanation written by the LLM from the source passage only (why the key is right, and why the student's answer is not), stored per answer so it is written once, plus the source sentence; without AI the stored explanation; "Ask more in the chat" opens Chat with the question filled in, nothing sent until Send |
| EXM-23 | Practice: stop at 3 wrong answers | Could | 9 | M4 | A switch "Stop after 3 wrong answers" next to the Practice buttons (remembered on the device; attempt mode `survival`); questions in random order with instant feedback; ends at the third wrong answer or the last question; shows the best streak and the personal record. Was a separate "Challenge" mode, folded into Practice on 2026-11-15 to keep two modes |
| EXM-24 | Essay questions | Should | 9 | M4 | From [IDEA-003](ideas.md). Type `essay` for theory and math: a model answer (or worked solution) and a rubric of 2–4 criteria whose weights add up to 100 (default: content 50, reasoning/steps 30, presentation 20). The AI scores each criterion 0–1, code adds them up by weight to a credit in quarters; a gap of more than 0.5 to the key-word coverage of the model answer → "check yourself". Without AI → key-word coverage only |
| EXM-25 | Photo of a handwritten answer | Could | 9 | M4 | From IDEA-003. On an essay question, "Photo of my work" reads the photo (PNG/JPG/WEBP) into the answer box with the AI; the student checks and fixes the text, then checks the answer as usual. The photo is not stored |

## 6. Library (LIB). Main data/retrieval capability (R3)

Every file is split into chunks with metadata (course, file, page, upload date) and indexed so chat
and exams can cite exact pages. Details in [architecture.md](architecture.md#retrieval).

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| LIB-01 | Upload files | Must | 4 | M3 | PDF/DOCX/PPTX/TXT/MD, ≤ 20 MB, choose course folder, progress bar; wrong type → clear message |
| LIB-02 | Process + index | Must | 4 | M3 | Extract per page → chunk → metadata → index → Ready; scanned PDF → "No text found"; failure → Retry; runs in background |
| LIB-03 | Upload safety check | Must | 5 | M3 (safeguards) | Instruction-like text flagged (`StoredFile.flagged`, `Chunk.flagged`), still usable, warning shown, SafetyEvent logged |
| LIB-04 | Organize files | Must | 5 | M3 | Create/rename/delete folders; move files; tags; deleting folder asks what to do with files |
| LIB-05 | Preview a file | Must | 5 | M3+M5 | Built-in viewer, jump to page, highlight cited passage; PDF direct, DOCX/PPTX as extracted text per page |
| LIB-06 | Search files | Must | 4 | M3 | Results: file, page, passage, ranked; keyword (FTS5) + meaning (embeddings) hybrid; filter course/type/tag |
| LIB-07 | Rename / download / delete | Must | 5 | M3 | Delete removes chunks + index; exams keep questions but show "source deleted" |
| LIB-08 | Summary + key terms | Should | 6 | M3 | 5 bullets + 10 terms, each with page; generated once, cached in `files.summary` |
| LIB-09 | Storage quota | Should | 6 | M3 | 200 MB/user; warn at 90 %; block at 100 % |
| LIB-10 | Saved tests folder | Should | 7 | M4+M3 | Exams + attempts listed under Tests; open, retake, duplicate, delete |
| LIB-11 | Shared course library (dropped) | – | – | M3 | Dropped by the lead on 2026-11-26 ([ADR 0015](decisions/0015-drop-shared-library.md)): every file belongs to one student. Was: read-only for all; `user_id = None`; source, license, date shown |
| LIB-12 | Highlight + note | Could | – | M3 | Private, searchable notes |
| LIB-13 | Photo of handwritten notes | Could | – | M3 | Upload PNG/JPG/WEBP → Gemini reads the text (via `src/ai/llm.py`) → indexed like any file; confidence shown, warning below 0.6; without the AI the file fails with a Retry hint |
| LIB-14 | Upload code files | Should | 9 | L | Added 2026-11-27 (ADR 0018). Source files (Agent 1 proposes py, js, ts, java, c, cpp, cs, go) upload like TXT, ≤ 20 MB and within the quota; chunked by lines, citations give line ranges; the code is read, never run; the injection scan (LIB-03) runs on it |
| LIB-15 | Read a diagram | Could | 9 | L | Added 2026-11-27 (ADR 0018). A picture of a diagram (workflow, flowchart, sequence) is read by the AI (through `src/ai/llm.py`) into text that keeps boxes, arrows and labels, not one `[diagram: …]` line; indexed like LIB-13 photos; confidence shown; without the AI the file fails with a Retry hint |

## 7. Progress (PRG)

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| PRG-01 | Planned vs actual hours | Should | 7 | M2 | Bar chart per day; weeks without data → empty state, not zeros |
| PRG-02 | Topic mastery | Should | 7 | M2+M4 | Grid red→green by recent accuracy; needs ≥ 3 answered questions per topic; click → questions + "Practice this topic" |
| PRG-03 | Course progress | Should | 7 | M2 | Tasks done/total, hours done/planned, next deadline; click filters Schedule |
| PRG-04 | Weekly report | Could | – | M2 | Sunday card; suggestion from rules, wording may use LLM |
| PRG-05 | Exam readiness | Could | 9 | M4 | From [IDEA-002](ideas.md). Per course: mean over the course's question topics of the credit on the last 10 answers (30 days); a topic never answered counts as 0; shows the three weakest topics and the weak-topic exam button; no data → says so, no number |
| PRG-06 | Coins and the answer streak | Could | 9 | M4 | From [IDEA-003](ideas.md). A submitted attempt with ≥ 3 answers pays 10 coins + 1 per fully right answer. Fully right answers in a row form a streak across attempts (skipped answers leave it alone, a wrong or partial one resets it); each multiple of 10 reached pays 5 × (streak ÷ 10) coins, at most 25. Coins and streak in the top bar, on the dashboard and on the result page |
| PRG-07 | Shop and boosts | Could | 9 | M4 | Spend coins: streak shield (a wrong answer keeps the streak, used automatically, up to 3), double coins (next finished attempt, up to 3), 50/50 hint (practice only, greys out 2 wrong options, up to 5) |
| PRG-08 | The penguin mascot and outfits | Could | 9 | M4 | "Cánh Cụt", an SVG penguin that cheers, smiles or comforts on the result page; skins bought once and worn one per slot (head, face, neck, body); limited items only on sale in their season (Christmas 1–31 Dec: Santa hat, Christmas sweater; Tết 20 Jan–28 Feb: áo dài), kept forever once bought |

## 8. Notifications (NTF)

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| NTF-01 | Session reminder | Should | 7 | M5 | `reminder_lead_minutes` before (default 10), in-app + browser (only after permission) |
| NTF-02 | Deadline alert | Should | 7 | M5 | 3 days and 1 day before + when at risk; no duplicates (`dedupe_key`) |
| NTF-03 | Notification center | Should | 6 | M5 | Newest first, mark read / all read, link to page, keep 30 days |
| NTF-04 | Email digest | Could | – | M5 | **Not done (skipped by lead, 2026-10-26):** needs a mail account and a weekly scheduler the local MVP does not have. The weekly report on Progress (PRG-04) shows the same information. `NotificationPreferences.email_digest` exists but nothing reads it; the Settings switch is hidden |
| NTF-05 | 2-hour deadline alert | Should | 9 | L | Added 2026-11-27. A last alert 2 hours before a task's deadline when the task is not done, in-app + browser (only after permission); no duplicates (`dedupe_key`); not sent for done tasks or deadlines already past |

## 9. Settings (SET)

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| SET-01 | Manage courses | Must | 3 | M5 | Add, rename, archive (hides, keeps files/history), color, credits |
| SET-02 | Study preferences | Should | 6 | M5+M2 | Session length 30–120, max h/day 0.5–10, break 0–30, preferred window, buffer days 0–3; all validated planner inputs |
| SET-03 | Appearance + language | Should | 6 | M5 | Light/dark/system; vi/en UI; assistant replies in the language the user writes in |
| SET-04 | Notification preferences | Should | 7 | M5 | Toggle per type, lead time |
| SET-05 | Privacy controls | Should | 7 | M5 | Shows what is sent to the AI (only retrieved passages, never whole files); toggle chat history saving; link to ACC-10 |
| SET-07 | Aquarium scenes | Could | 9 | L | Added 2026-11-27 ([ADR 0017](decisions/0017-penguin-aquarium-theme.md)). "Aquarium scenes: lively / calm / off" stored on the account (proposed field, needs a `schema:` PR); off = still pictures only, as under `prefers-reduced-motion`; the system's reduced-motion setting always wins |

## 10. Wellbeing (WEL)

Added 2026-10-30 (proposed by Khoa (M4), approved by lead; owners not assigned yet, `?`).

| ID | Use case | Pri | Wk | Owner | Accept |
|---|---|---|---|---|---|
| WEL-01 | Talk it out | Could | – | ? | Separate "Talk" space, not mixed with study chat; AI listens and encourages, never diagnoses or gives medical advice; fixed banner "This is an AI, not a counselor" + school counseling contact; crisis words (deterministic rule list, vi + en) → stop the normal reply, show counseling contact and emergency help, log a SafetyEvent without the message text; these chats are not saved to evaluation logs; user can delete them |
| WEL-02 | Suggest a study spot | Could | – | ? | Places come from a curated list file in the repo (library, study rooms, cafés near campus), never invented by the LLM; filter by group size, open hours, wifi, price; each place shows its source and the date it was last checked |

## Build order

| Week | Build | Use cases |
|---|---|---|
| 3 | App shell, sign up/in/out, empty pages, chat stub reply | ACC-01–03, SCH-01, SET-01 |
| 4 | Upload + index, search, tasks + free time, generate plan, chat with sources | LIB-01–02, LIB-06, SCH-02–04, CHT-01, CHT-03 |
| 5 | All remaining Musts (exams MC only) | ACC-06, DSH-01–02, CHT-02, CHT-04–05, SCH-05–08, EXM-01–03, 06, 08, 10, LIB-03–05, LIB-07 |
| 6–8 | Shoulds, evaluation-feeding first: CHT-09, EXM-09, SCH-11 | Should |
| 9–10 | Coulds only if demo is stable; else polish + docs | Could |

If week 4 slips, cut first: non-MC question types, drag-and-drop, onboarding step 4.

Count: 33 Must, 41 Should, 28 Could = 102 (counted 2026-11-20, after EXM-16–25 and PRG-05–08 were
added). SET-01 is counted Must in the spec. Since 2026-11-27: 33 Must, 46 Should, 30 Could = 109,
after ACC-12, CHT-17, CHT-18, LIB-14, LIB-15, NTF-05 and SET-07 were added. CHT-15, CHT-16 and
SET-06 are skipped on purpose: those IDs were already used in branch names
(`m2/cht-15-longer-memory`, `m2/cht-16-web-search`, `m2/set-06-user-ai-key`).

## Build status

Checked by Khôi (lead) with Claude Code on 2026-11-20 against the code at `4b63a48` (after PR #9),
with `pytest` (267 passed) and a browser run of every page. "Built by" names the people and the
[LOGBOOK.md](../LOGBOOK.md) rows (r1 = row 1); the first version of almost every use case came from
the lead's scaffold sessions (rows 1–11). Member 3 (Quan) first built in PR #46 (row 104); member 5
(Hà) worked with Khoa in the Fifth week (row 106). Update a row in the same PR that changes the status.

✅ works in the review (this is not the full "done" definition of the engineering rules) ·
🟡 partly: an acceptance rule fails or is missing · ⬜ not built · ⏸ deferred or skipped by the lead

Totals: ✅ 92 · 🟡 4 · ⬜ 3 · ⏸ 3 = 102 (after LIB-11 was dropped on 2026-11-26, row 105).
Since 2026-11-27: ✅ 99 · 🟡 4 · ⬜ 3 · ⏸ 3 = 109 (the seven new use cases were built on 2026-11-28; CHT-14, WEL-01 and WEL-02 are not built).

| ID | Status | Built by | Notes from the 2026-11-20 check |
|---|---|---|---|
| ACC-01 | ✅ | Khôi (r1) | |
| ACC-02 | ✅ | Khôi (r1) | |
| ACC-03 | ✅ | Khôi (r1, r5); Khôi (r49) | Fixed 2026-11-21 (r49): any 401 clears cached pages and signs the student out in the app, and a page restored by Back is checked again, so Back after sign-out lands on sign-in |
| ACC-04 | ✅ | Khôi (r5) | |
| ACC-05 | ✅ | Khôi (r4, r5) | Reset link is printed in the server log (no mail server) |
| ACC-06 | ✅ | Khôi (r5); Khôi (r49) | Fixed 2026-11-21 (r49): until a grid is saved, the planner uses every day 06:00–23:59 as free time, so the first plan is not empty |
| ACC-07 | ✅ | Khôi (r4, r5) | |
| ACC-08 | ✅ | Khôi (r4, r5); Khôi (r49) | Fixed 2026-11-21 (r49): without `python -m src.seed --demo`, visitors see "not available right now" and a pointer to Try as guest; the command goes to the server log |
| ACC-09 | ⏸ | – | Deferred by the lead (2026-10-26) |
| ACC-10 | ✅ | Khôi (r4, r5) | |
| ACC-11 | ✅ | Khôi (r3); Phong (r18) | |
| ACC-12 | ✅ | Khôi ([#57](https://github.com/minhkhoidino-maker/StudyMate/pull/57), [#60](https://github.com/minhkhoidino-maker/StudyMate/pull/60), [#83](https://github.com/minhkhoidino-maker/StudyMate/pull/83)) | Built 2026-11-28; learner level kept on the account (ADR 0018) |
| DSH-01 | ✅ | Khôi (r5) | |
| DSH-02 | ✅ | Khôi (r5); Phong (r19, r21, r25) | |
| DSH-03 | ✅ | Khôi (r4, r5); Phong (r21, r25) | |
| DSH-04 | ✅ | Khôi (r5) | |
| DSH-05 | ✅ | Khôi (r4, r5); Khôi (r49) | With real Gemini the parse took about 20 s and fell back to the rules; the fallback title is short since r49 ("OOP lab 3", not the whole sentence) |
| DSH-06 | ✅ | Khôi (r4, r5) | |
| CHT-01 | ✅ | Khôi (r1, r4, r5); Khôi (r49) | Real Gemini answers took 30–60 s, over the 20 s timeout, so students got the quoted-passages fallback; the AI is given only the first 300 characters of each passage; no memory of earlier messages. Markdown is rendered since r49 |
| CHT-02 | ✅ | Khôi (r4, r5) | |
| CHT-03 | ✅ | Khôi (r1, r5, r9); Khôi (r49) | One source chip per file page since r49 (several passages from one page showed repeated chips) |
| CHT-04 | ✅ | Khôi (r1) | |
| CHT-05 | 🟡 | Khôi (r1; r15 docs) | Code still declines short general questions ("What holiday is today?"); the new rule waits for IDEA-001 Phase 3. A pasted homework question without "do it for me" wording ("Bài 1 (2 điểm): Viết hàm…") passes every rule and can be answered in full: `explain_general.md` has no graded-work rule (a fix was built in PRs #11 and #12 but closed without merging on 2026-11-21) |
| CHT-06 | ✅ | Khôi (r4, r5); Khoa (r43) | |
| CHT-07 | ✅ | Khôi (r4, r5); Khoa (r67, r75) | Since r67 (ADR 0010) the library is used only when a file is attached or named in the question. Since r75 a new file can be uploaded from the chat's attach menu: it goes to the Library root and is attached once read |
| CHT-08 | ✅ | Khôi (r5) | |
| CHT-09 | ✅ | Khôi (r5) | |
| CHT-10 | ✅ | Khôi (r4, r5) | |
| CHT-11 | ✅ | Khôi (r5) | |
| CHT-12 | ✅ | Khôi (r5) | |
| CHT-13 | ✅ | Khôi (r4, r5); Khôi (r49) | Fixed 2026-11-21 (r49): a new account takes the language chosen on the landing page, and signing in switches the UI to the account language |
| CHT-14 | ⬜ | Use case written by Khoa (r12) | Not built |
| CHT-17 | ✅ | Khôi ([#60](https://github.com/minhkhoidino-maker/StudyMate/pull/60), [#83](https://github.com/minhkhoidino-maker/StudyMate/pull/83), [#84](https://github.com/minhkhoidino-maker/StudyMate/pull/84), [#88](https://github.com/minhkhoidino-maker/StudyMate/pull/88)) | Built 2026-11-28: lesson tab, `GET /chat/conversations/{id}/lesson` |
| CHT-18 | ✅ | Khôi ([#60](https://github.com/minhkhoidino-maker/StudyMate/pull/60), [#83](https://github.com/minhkhoidino-maker/StudyMate/pull/83)) | Built 2026-11-28 (ADR 0018) |
| CHT-19 | ✅ | Khôi (built 2026-11-29 on branch `lead/cht-19-side-chat`) | Schema v1.22; `ChatSend.side_of`, `GET /chat/conversations/{id}/side` |
| SCH-01 | ✅ | Khôi (r5); Phong (r17, r22, r24, r37, r38) | |
| SCH-02 | ✅ | Khôi (r4, r5); Phong (r30, r32–36) | |
| SCH-03 | ✅ | Khôi (r4, r5); Phong (r17, r26, r27); Khôi (r49) | Fixed 2026-11-21 (r49): the untouched grid now counts as free time (see ACC-06); grid cells are read out with the day name ("Monday 06:00 Free") |
| SCH-04 | ✅ | Khôi (r4); Phong (r19–21, r25, r29, r40); Khôi (r49) | Fixed 2026-11-21 (r49): new accounts get a 08:00–22:00 study window, so plans no longer start at 06:00 (editable in Settings) |
| SCH-05 | ✅ | Khôi (r4, r5); Phong (r40) | |
| SCH-06 | ✅ | Khôi (r4, r5); Phong (r22, r26, r27) | |
| SCH-07 | ✅ | Khôi (r4, r5, r50); Phong (r30, r31, r40, r41) | Fixed 2026-11-21 (r50): the "Your plan changed" bar no longer comes back after Update plan; marking a session missed raises it once, and old missed sessions kept in every new plan no longer count |
| SCH-08 | ✅ | Khôi (r4, r5); Phong (r30) | |
| SCH-09 | ✅ | Khôi (r5); Phong (r19, r23, r26–29) | |
| SCH-10 | ✅ | Khôi (r4, r5); Phong (r28) | |
| SCH-11 | ✅ | Khôi (r4, r5) | |
| SCH-12 | ✅ | Khôi (r5) | |
| SCH-13 | ✅ | Khôi (r5) | |
| SCH-14 | ✅ | Khôi (r5) | |
| EXM-01 | ✅ | Khôi (r4, r5); Khoa (r44) | |
| EXM-02 | ✅ | Khôi (r4, r5); Khoa (r44) | |
| EXM-03 | ✅ | Khôi (r4); Khoa (r43) | When the AI is unavailable the student is not told the questions are offline fill-in-the-blank ones, and all of them got the same topic |
| EXM-04 | ✅ | Khôi (r4, r5); Khoa (r43) | |
| EXM-05 | ✅ | Khôi (r4, r5) | |
| EXM-06 | ✅ | Khôi (r5); Khoa (r42) | |
| EXM-07 | ✅ | Khôi (r5); Khoa (r42) | |
| EXM-08 | ✅ | Khôi (r4); Khoa (r43) | |
| EXM-09 | ✅ | Khôi (r4); Khoa (r44) | |
| EXM-10 | ✅ | Khôi (r4, r5) | |
| EXM-11 | ✅ | Khôi (r4, r5) | |
| EXM-12 | 🟡 | Khôi (r4, r5); Khoa (r43) | Weak topics feed DSH-03 only, not the planner |
| EXM-13 | ✅ | Khôi (r6) | |
| EXM-14 | ✅ | Khôi (r6) | Cards are kept in the browser only |
| EXM-15 | ✅ | Khôi (r4, r5); Khoa (r42) | |
| EXM-16 | ✅ | Khoa (r43) | |
| EXM-17 | ✅ | Khoa (r43, r44) | |
| EXM-18 | ✅ | Khoa (r43) | Rewording not yet tried with real Gemini (r43) |
| EXM-19 | ✅ | Khoa (r43) | |
| EXM-20 | ✅ | Khoa (r43) | |
| EXM-21 | ✅ | Khoa (r43, r44); Quan (r104) | Up to 5 matching lecture pages per question (`GET /questions/{id}/references`, r104) |
| EXM-22 | ✅ | Khoa (r44) | |
| EXM-23 | ✅ | Khoa (r43, r44) | |
| EXM-24 | ✅ | Khoa (r44) | Essay grading not yet tried with real Gemini (r44) |
| EXM-25 | ✅ | Khoa (r44) | |
| LIB-01 | ✅ | Khôi (r4, r5); Khoa (r44) | |
| LIB-02 | ✅ | Khôi (r4); Khôi (r49) | Fixed 2026-11-21 (r49): a chunk's overlap starts at the beginning of a word |
| LIB-03 | ✅ | Khôi (r1, r4) | |
| LIB-04 | ✅ | Khôi (r4, r5); Quan (r104) | Select several files and delete them at once (r104) |
| LIB-05 | ✅ | Khôi (r5, r9); Quan (r104) | Files not opened for 7 days are listed first as "needs review" (r104) |
| LIB-06 | ✅ | Khôi (r4, r6); Khôi (r49) | Vietnamese queries on English notes: hit@3 0.00 offline; the top-bar search never searches exams or chats. The top-bar search works while the Library is open since r49 |
| LIB-07 | ✅ | Khôi (r4, r5) | |
| LIB-08 | ✅ | Khôi (r4, r5); Quan (r104) | Good summary with real Gemini, but it took 91 s. Cheat sheet (formulas and terms, editable) and AI tags on upload (r104) |
| LIB-09 | ✅ | Khôi (r4, r5) | |
| LIB-10 | ✅ | Khôi (r4, r5); Khoa (r44) | |
| LIB-11 | ⏸ | Khôi (r4); Quan (r104) | Dropped by the lead on 2026-11-26 (ADR 0015); removed in PR #46 and its follow-up (r105) |
| LIB-12 | 🟡 | Khôi (r6) | Notes are kept in the browser only; the student cannot highlight text (only cited passages are highlighted) |
| LIB-13 | ✅ | Khôi (r7) | |
| LIB-14 | ✅ | Khôi ([#83](https://github.com/minhkhoidino-maker/StudyMate/pull/83)) | Built 2026-11-28 (code files upload and read) |
| LIB-15 | ✅ | Khôi ([#83](https://github.com/minhkhoidino-maker/StudyMate/pull/83)) | Built 2026-11-28: prompt `read_diagram.md`; the PR title names LIB-14 only |
| PRG-01 | ✅ | Khôi (r4, r5) | |
| PRG-02 | ✅ | Khôi (r4, r5); Khoa (r43) | |
| PRG-03 | 🟡 | Khôi (r4, r5) | The course card opens the Schedule but does not filter it by course |
| PRG-04 | ✅ | Khôi (r5) | |
| PRG-05 | ✅ | Khoa (r43) | |
| PRG-06 | ✅ | Khoa (r44) | |
| PRG-07 | ✅ | Khoa (r44) | |
| PRG-08 | ✅ | Khoa (r44, r45); Khôi (r49) | Fixed 2026-11-21 (r49): on phones the penguin is hidden and the Ask button is a small round icon, so Quick add is no longer covered |
| NTF-01 | ✅ | Khôi (r4, r5) | |
| NTF-02 | ✅ | Khôi (r4) | |
| NTF-03 | ✅ | Khôi (r5); Khôi (r49) | Fixed 2026-11-21 (r49): texts follow the account language, which now matches the UI (see CHT-13) |
| NTF-04 | ⏸ | – | Skipped by the lead (r8) |
| NTF-05 | ✅ | Khôi ([#65](https://github.com/minhkhoidino-maker/StudyMate/pull/65)) | Built 2026-11-28 with the NTF-02 deadline alerts |
| SET-01 | ✅ | Khôi (r1, r5); Khôi (r49) | Fixed 2026-11-21 (r49): an active course code can't be added twice (warning while typing, `COURSE_CODE_TAKEN` from the server); colour buttons have names |
| SET-02 | ✅ | Khôi (r5); Phong (r21, r24, r25) | |
| SET-03 | ✅ | Khôi (r5); Phong (r38); Khôi (r49) | Fixed 2026-11-21 (r49): the landing-page language is saved to a new account |
| SET-04 | ✅ | Khôi (r4, r5) | |
| SET-05 | ✅ | Khôi (r5) | |
| SET-07 | ✅ | Khôi ([#58](https://github.com/minhkhoidino-maker/StudyMate/pull/58), [#82](https://github.com/minhkhoidino-maker/StudyMate/pull/82)) | Built 2026-11-28: scene setting saved on the account (ADR 0017) |
| WEL-01 | ⬜ | Use case written by Khoa (r12) | Not built, no owner |
| WEL-02 | ⬜ | Use case written by Khoa (r12) | Not built, no owner |
