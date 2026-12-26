# Schema changelog

Every change to `src/models/schemas.py` gets a row here, in the same PR (reviewed by the lead).
Newest first.

## v2.30, 2026-12-14: Exam distractor & sub-statement explanation budget

No database table change: increases `ExamAiDraft.explanation` max length (`800` → `1400`) so AI-authored `multiple_choice` and `true_false` questions can concisely explain why the right answer holds and why distractors / false statements are incorrect.

| Change | Why |
|---|---|
| `ExamAiDraft.explanation` (`max_length=1400`) | Allow concise explanations covering both the correct answer and incorrect distractors/statements |

## v2.29, 2026-12-14: Expose essay rubric on QuestionPublic

No database table change: exposes existing `QuestionRow.rubric` on `QuestionPublic` while keeping `correct_answer` and `explanation` hidden.

| Change | Why |
|---|---|
| `QuestionPublic.rubric` | Students taking an `essay` exam question see its rubric criteria and weights in `GET /attempts/{id}/questions` instead of an empty rubric box |

## v2.28, 2026-12-14: AI whiteboard supplement mode

No database table change: supplemented cards are standard `AssetRow` rows appended without trashing existing cards.

| Change | Why |
|---|---|
| `BookAiBuildRequest` | Optional `mode` (`"rebuild" \| "append"`) and `instruction` for `POST /books/{id}/ai-build` so students can either rebuild or supplement the whiteboard |
| `BookSupplementCard`, `BookSupplementBatch` | Internal structured JSON schema for generating complementary `text`, `flashcard`, or `quiz` cards on the whiteboard |

## v2.27, 2026-12-14: Non-AI Lecture creation & manual groups (Units)

Adds `lectures.ai_structured` (`BOOLEAN DEFAULT 1`, auto-migrated by `init_db`).

| Change | Why |
|---|---|
| `Lecture.ai_structured`, `LectureCreate.use_ai` | Allow creating a lecture without AI (`use_ai=false`) as a flat list of the Books' `text` cards while keeping user-created groups intact on sync |
| `LectureUnitCreate`, `LectureUnitUpdate`, `LessonUpdate.{unit_id,position,title}` | Allow creating, renaming, reordering, and deleting manual groups (`POST /lectures/{id}/units`, `PATCH/DELETE /units/{id}`) and moving lessons between groups |

## v2.26, 2026-12-14: AI-authored Exams (no fill-blank) & multi-statement True/False

No database table change: multi-statement `true_false` questions store 2–4 sub-statements in `questions.options` and `"true|false|..."` in `questions.correct_answer`.

| Change | Why |
|---|---|
| `Question.check_options` | Support multi-statement `true_false` (2–4 distinct sub-statements with pipe-joined `"true\|false"` key) alongside single-statement `true_false` |
| `ExamCreate.has_sources` | Reject `QuestionType.fill_blank` in new exam requests |
| `ExamAiDraft`, `ExamAiBatch` | Internal structured JSON schema for AI-authored Exam generation (`multiple_choice`, `true_false`, `short_answer`, `essay`) |

## v2.25, 2026-12-14: Lesson AI supplement & Book-first lecture display

Adds nullable column `lecture_lessons.ai_supplement_markdown` (`init_db` migrates existing SQLite tables automatically).

| Change | Why |
|---|---|
| `LectureLesson.ai_supplement_markdown`, `lecture_lessons.ai_supplement_markdown` | Store an optional AI supplement alongside the original Book content without overwriting it |
| `LessonGenerateRequest.mode` (`"rewrite" \| "supplement"`) | Distinguish rewriting the whole lesson (`content_markdown`) from adding an AI supplement below the Book content |

## v2.24, 2026-12-13: Study document File card format (`AssetFormat.file`)

Additive union member in `AssetContent` (`FileContent`) stored inside existing `assets.content` JSON; no table change.

| Change | Why |
|---|---|
| `DOC_CARD_FILE_TYPES`, `AssetFormat.file`, `FileContent`, `AssetContent \| FileContent` | Let students attach a study document directly as one downloadable whiteboard File card via `POST /books/{book_id}/files` without A13 chapter splitting |

## v2.23, 2026-12-13: AI 2-step document-to-whiteboard chapter builder

No table change: chapter cards are standard `AssetRow` (`format="text"`) rows linked to their `StoredFile`.

| Change | Why |
|---|---|
| `BookChapterPlan`, `BookOutlinePlan` | Structured JSON schema for Step 1 AI chapter grouping of uploaded documents/slides (internal) |

## v2.22, 2026-12-13: AI-authored Quiz Game (MC/TF only) and lecture scope

Migration `d9f3b5c7e210` adds `questions.by_ai` and `quiz_sessions.lecture_id`. Nothing is removed.

| Change | Why |
|---|---|
| `questions.by_ai` | Separate AI-authored Quiz Game questions from legacy rule-based bank rows |
| `quiz_sessions.lecture_id` / `QuizSession.lecture_id` / `QuizStart.lecture_id` | Keep "This Lecture" Quiz Game strictly scoped to that lecture's Books & AI lessons |
| `QuizStart.refresh` | Let the student ask AI for a fresh set of Quiz Game questions |
| `QuizGameDraft`, `QuizGameBatch` | Structured JSON schema for AI-authored MC/TF Quiz Game questions (internal) |

## v2.21, 2026-12-13: AI-generated lectures, lazy lesson content, highlight-to-explain and outdated flag

Migration `c8e2a4b6d109` adds columns to `lectures`, `lecture_units`, and `lecture_lessons`. Nothing is removed.

| Change | Why |
|---|---|
| `lectures.outdated` / `Lecture.outdated` | Flag when source Books change after `built_at` instead of silently rebuilding with AI; user clicks one button to update |
| `lecture_units.summary` / `LectureUnit.summary` | AI-written unit goal/summary |
| `lecture_lessons.objective`, `estimated_minutes`, `missing_concepts`, `content_markdown`, `ai_notes`, `generated_at` (and on `LectureLesson`) | 2-step AI lecture pipeline: outline first, lazy AI-written Markdown per lesson, plus highlight-to-explain notes saved directly on the lesson |
| `LessonGenerateRequest`, `LessonExplainRequest` | `POST /lessons/{id}/generate` and `POST /lessons/{id}/explain` |
| `LectureOutline`, `LectureOutlineUnit`, `LectureOutlineLesson` | Structured JSON schema for AI curriculum planning (internal, not returned by API) |

## v2.20, 2026-12-13 (Quan, M3, with Antigravity): multi-wing bookshelf positions

No table change: shelf placement is stored inside `books.board` JSON (`BoardState.shelf`).

| Change | Why |
|---|---|
| Added `ShelfPosition`, `BookShelfPlacement`, `ShelfLayoutUpdate`, `ShelfLayout`; added `BoardState.shelf` | Persist 3D Gallery Wing `(deck, bay, slot)` placements per Book across devices and auto-overflow beyond 25 books into 2–n bookshelves (`GET/PATCH /books/shelf`) |

## v2.19, 2026-12-12 (Khôi, lead, with Claude Code): removals part 1 + A23 (WP20, D24, D25)

Migration `a9c4e7d2b318` drops the tables `wallets`, `coin_events`, `owned_items`, `folders`, and the columns `attempts.reward`, `files.folder_id`.

| Change | Why |
|---|---|
| Removed `CoinReason`, `ItemKind`, `SkinSlot`, `ShopItem`, `OwnedItem`, `CoinEvent`, `Wallet`, `Shop`, `PurchaseCreate`, `EquipUpdate`, `AttemptReward`, `FiftyFifty`, `FiftyFiftyRequest`, `Attempt.reward` | Coins, shop, boosts and the 50/50 hint are gone; stars replace them (D24 item 1) |
| Removed `AttemptResult.best_streak`, `record_streak` | D20 / D24 item 2 |
| Removed `FolderCreate`, `Folder`, `StoredFile.folder_id`, `StoredFileUpdate.folder_id` | Library folders are gone (D25) |
| `Answer.hidden_options` kept, never set | stored exam answers may still hold it |
| `NotificationType.review_due` | Quiz game cards due, sent at the A23 hour |
| Removed `LessonAnswer` and table `lesson_answers` (migration `b7d3f1a9c642`) | The chat's unit quiz moved to the Lecture module (D24 item 6, D26); `lesson_states` stays for guided solving |
| Removed `StudySuggestion`; added `ButlerPlanRefresh`, `ButlerTaskRef` | `GET /dashboard/next` is gone (D24 item 3); the butler's `plan.refresh` and `task.delete` replace the chat's plan preview and delete card (item 8) |
| Removed `ExplainLevel`, `ChatSend.explain_level`, `Request.explain_level`, `Response.decided_by`, `Response.ai_calls`, `AiCallTrace` | CHT-10 and CHT-11 are gone (D24 item 7) |

## v2.18, 2026-12-12 (Khôi, lead, with Claude Code): reading pictures (WP19)

No table change: an asset's content is JSON.

| Change | Why |
|---|---|
| `ImageContent.read_confidence` | How sure A03 is of the reading |
| `ImageContent.unreadable` | OCR gave up and no AI could read it ("could not read" on the card) |

## v2.17, 2026-12-11 (Khôi, lead, with Claude Code): live co-editing (WP18)

No schema or table change: the WebSocket messages are JSON described in docs/api.md "Live co-editing" (not app data stored anywhere); locks and merge state live in memory.

## v2.16, 2026-12-11 (Khôi, lead, with Claude Code): sharing (WP17)

No table change: `book_members` came in v2.0.

| Change | Why |
|---|---|
| `BookMemberUpdate` | The owner changes a member's role (editor / viewer) |
| `MemberSchedule` | Each member chooses whether to schedule a shared Book |

## v2.15, 2026-12-11 (Khôi, lead, with Claude Code): the butler (WP16)

No table change: `butler_actions` came in v2.0; the new enum values are stored as strings.

| Change | Why |
|---|---|
| `ButlerActionStatus.confirmed` | The student said yes; the plan runs step by step (live editing) |
| `ButlerMessage`, `ButlerReply`, `ButlerConfirm` | The butler box, its reply, and AI's reading of an own-words reply (A20) |
| `ButlerTaskEdit`, `ButlerSessionMove`, `ButlerSessionRef`, `ButlerRestDay` | Arguments of catalogue actions (seam S11); `task.add`, `book.create` and `lecture.start` use `TaskCreate`, `BookCreate`, `LectureCreate` |
| `ButlerSuggestion` | The small suggestions at the right moment |
| `SafetyKind.graded_work` | Graded work is answered and kept as evidence instead of declined |

## v2.14, 2026-12-11 (Khôi, lead, with Claude Code): Quiz game (WP15)

No table change: `quiz_sessions` and `review_cards` came in v2.0.

| Change | Why |
|---|---|
| `QuizStart`, `QuizQuestion`, `QuizSessionView`, `QuizAnswer`, `QuizFeedback` | Playing a session: no answer shown until answered (A14) |
| `QuizCourseResult`, `QuizSummary`, `QuizRecord` | The card after a session and quiz records per Course |

## v2.13, 2026-12-11 (Khôi, lead, with Claude Code): Lecture module (WP14)

No table change: the lecture tables came in v2.0; gaps are computed when a lecture is read.

| Change | Why |
|---|---|
| `LectureCreate`, `LectureUpdate`, `LessonUpdate` | Make a lecture, rename it, switch its scheduling, mark a lesson (A12) |
| `LectureUnitView`, `LectureView` | A lecture with its units, lessons, open gaps and the assets it wrote |
| `ExplainRequest` | "I don't understand this spot" → AI column note with the highlight |
| `GuidedHintRequest`, `GuidedHint` | Guided solving: hint → partial step → full solution |

## v2.12, 2026-12-11 (Khôi, lead, with Claude Code): organize and asset search (WP13)

No table change: the board is a JSON column, asset passages use the v2.0 `chunks.asset_id`.

| Change | Why |
|---|---|
| `BoardState.undo` (stored, never returned) | The board and suggested arrows before Organize, for Undo (A02) |
| `OrganizeResult`, `RelatedAsset`, `GraphNode`, `BookGraph` | Organize, related assets and the graph view (A02) |
| `OrganizeProposal` | AI's arrows in the A02 check (A17); not returned by the API |

## v2.11, 2026-12-11 (Khôi, lead, with Claude Code): task link, study time, progress, timetable (WP12)

One column (migration `f2a6c81d9e35`). Nothing is removed.

| Change | Why |
|---|---|
| `study_time_events.asset_id` / `StudyTimeEvent.asset_id` | Real minutes per asset for A01's personal time estimate (A22 → A01) |
| `NotificationType.low_day` | The one 20:00 reminder on a low day (D16) |
| `TaskLinkPick` | AI's pick in the A06 check (A17); not returned by the API |
| `StudyTimeCreate`, `TimerStart`, `StudyTimeDay` | Focus timer stop / start and minutes per day (A22) |
| `DailyItem`, `DailyProgress`, `WeeklyProgress`, `HabitProfile` | Daily panel, Weekly view, habit profile (A18) |
| `TimetableRow`, `TimetableImport`, `TimetableImportResult` | Timetable import that creates the Courses it names (D18) |

## v2.10, 2026-12-11 (Khoa, M4, with Claude Code): planner part 2 (WP11). Not reviewed yet

Columns in three tables and one new table (migration `e7f19a3c6b24`). Nothing is removed.

| Change | Why |
|---|---|
| `PlanRule` | The rules that may give way to a deadline, the mildest first (R51) |
| `BrokenRule`; `StudyPlan.rules_broken` is a list of it, `StudySession.rules_broken` a list of `PlanRule` | Say which rule was broken, for what and when (R53). Both were plain lists, always empty until now |
| `DeadlineState`, `DeadlineTarget`, `DeadlineRisk`; `study_plans.risks` / `StudyPlan.risks` | Deadline check (R35, R48, R54) and in-between targets (R33) |
| `study_preferences.refused_rules` / `StudyPreferences.refused_rules` (+ `StudyPreferencesUpdate`) | The student refuses a broken rule (R36) |
| `tasks.on_lesson_hour` / `Task.on_lesson_hour` (+ `TaskUpdate`), `LessonHour`, `TodayView.lesson_hours` | Exams on a lesson hour (R28–R30); false = taken off by the student |
| `order_pairs` table, `OrderSide`, `OrderPair` | "Chose X over Y", to learn the order the student likes (R57) |
| `study_preferences.quiet_suggestions`, `PrioritySuggestion`, `PrioritySuggestionAnswer` | The suggestion to raise a Course's priority, quiet for 14 days after an answer. The column is not returned by the API |
| `study_plans.load` / `StudyPlan.load` | This week's load (D16) |
| `study_plans.kept_rules`, `RuleProposal`, `PlanReason.rules_checked` | AI's check of a plan that breaks rules (A17, R47) |
| `WorkItem.since`, `total` | For the in-between targets; not returned by the API |

## v2.9, 2026-12-11 (Khoa, M4, with Claude Code): planner part 1 (WP10). Not reviewed yet

Three tables get columns (migration `d4e8b27c5a13`). Nothing is removed.

| Change | Why |
|---|---|
| `study_preferences.study_dates` / `StudyPreferences.study_dates` | Rest days the student opened with "Study today" (R7); only the API writes it, so it is not in `StudyPreferencesUpdate` |
| `study_sessions.by_hand` / `StudySession.by_hand` | A session the student placed or dragged stays there in automatic replans (R36) |
| `study_plans.book_shortfalls`, `confidence`, `changed_at`; the same fields in `StudyPlan` | Book hours that do not fit (R45), how sure the plan is (R47), when `changes` happened (R44) |
| `TodayView.rest_day` | The Today page shows "Rest day" and the "Study today" button (R6) |
| `WorkItem`, `WorkPart` | What the planner plans: an open task or a chosen Book (seam S5); not returned by the API |
| `PlanReason` | The values of `PlanChange.reason`, so the UI can translate them |

## v2.8, 2026-12-11 (Khoa, M4, with Claude Code): stars and milestones (WP09). Not reviewed yet

| Change | Why |
|---|---|
| `study_preferences.star_levels` (JSON, migration `c3a1f0d92e47`) | Each student's levels by date (A04): new levels never change the label of an old day |
| `StarLabel`, `StarLevels`, `StarDay`, `StarProgress` | `GET /progress/stars` |

## v2.7, 2026-12-11 (Khoa, M4, with Claude Code): exams from Books (WP08). Not reviewed yet

No table change. `Source` is the only shape that gets looser.

| Change | Why |
|---|---|
| `ExamCreate`: `source_book_ids`, `source_asset_ids`, `whole_course`; `source_file_ids` may be empty when one of them is given | An exam from one or several Books, a whole Course or chosen assets (Exam module) |
| `ExamSettings.personalized` (default true) | More questions on weak assets, old mistakes again |
| `QuestionDraft` | A question the rules made, before it is saved (A07); not returned by the API |
| `FeltLevel`, `WrongAnswersAsset` | `PUT /exams/{id}/felt-level`, `POST /attempts/{id}/mistakes` |
| `Source`: `file_id` and `chunk_id` may be null; new `asset_id`, `book_id` | The source of a question can be an asset; A19 (WP13) needs the same |

## v2.6, 2026-12-11 (Khoa, M4, with Claude Code): answer pipeline (WP07). Not reviewed yet

Additive, no table change (`attempts.answers` is JSON). Touches `Answer` and `AnswerSubmit`.

| Change | Why |
|---|---|
| `Answer` and `AnswerSubmit`: `certainty`, `time_ms` (optional) | Sure / Not sure / Don't know and the answer time (A21). `sure` still works: it is read as sure / not_sure, and filled from `certainty` |
| `Certainty` moved above `Answer` in the file | `Answer` needs it; no change in values |
| `TopicState` | `GET /progress/mastery` and seam S9 `weak_topics` (A08) |
| `ComparisonGradeRequest`, `PanelGrade`, `ComparisonGrade` | `POST /assets/{id}/grade` (A16) |

## v2.5, 2026-12-11 (Khoa, M4, with Claude Code): asset measurement (WP06). Not reviewed yet

Additive, no table change (`assets.measure` is JSON).

| Change | Why |
|---|---|
| `AssetMeasure.effort_notes` | Why an asset earns fewer stars: copy, paste, machine, gibberish, repeated, off_topic (A21) |
| `AssetCreate.editing_seconds`, `AssetUpdate.editing_seconds` (optional) | The editor tells how long the student worked, for the "big paste in seconds" check (A21) |
| `MeasureProposal` | AI's version of a measurement, logged in shadow mode (A17) |

The personal time factor (A01) and the rating bias (A10) are worked out from stored rows when
needed, so they have no column.

## v2.4, 2026-12-11 (Khoa, M4, with Claude Code): File → Book (WP05). Not reviewed yet

Additive, no table change.

| Change | Why |
|---|---|
| `VIDEO_FILE_TYPES`, `BOOK_FILE_TYPES`; `StoredFile.file_type` accepts all of them | A Book can be made from ODT, XLSX, CSV, IPYNB, MP4 and WEBM too; the Library keeps `ALLOWED_FILE_TYPES` |
| `AssetSourceRef.order`, `.headings`, `.confidence` (optional) | A13 output: source order, heading tree and confidence, read by A02 and A12 |
| `UploadMode`, `BookUpload`, `CourseBookCreate` | `POST /books/upload` (3 choices of the "has a file" dialog) and `POST /books/from-course` |
| `FileBlock`, `FileStructure`, `AssetPiece` | What A13 passes between reading, cutting and saving; not returned by the API |
| `SplitPiece`, `SplitProposal` | The AI referee's version of a cut: block numbers and titles only, never text |

## v2.3, 2026-12-11 (Khôi, lead, with Claude Code): asset requests (WP04)

Additive, no table change.

| Change | Why |
|---|---|
| `AssetCopy`, `LinkAssetCreate`, `CsvImport`, `SessionNoteCreate` | Asset note: copy to another Book; web link → Links asset; Anki/Quizlet CSV → flash cards; "Session note" after a mission → Text box (answer sheet #11) |

## v2.2, 2026-12-11 (Khôi, lead, with Claude Code): Book card (WP03)

Additive, no table change.

| Change | Why |
|---|---|
| `BookCard` | The closed Book as a "description paper" on the Dashboard and the Course's Books tab: Course, assets count and % studied, study time left (A01), the student's own stars (private), linked tasks (A06), scheduled or not, members when shared (Book note, answer sheet #10) |

## v2.1, 2026-12-11 (Khôi, lead, with Claude Code): referee results (WP02)

Additive, no table change.

| Change | Why |
|---|---|
| `RefereeDecision` | What `referee.review` (seam S6) hands back: the kept result, the outcome, whether AI's result was used, the log row |
| `RefereeWinRate` | A17's required "measurement of when AI gives the better result": AI win share per algorithm and confidence bucket |

## v2.0, 2026-12-11 (Khôi, lead, with Claude Code): StudyMate v2 (ADR 0020, WP01)

The database for the v2 rebuild, in one migration (`alembic/versions/b828ce4d33fd_…`). Tables
follow the vault's database list (`docs/v2/01 Four questions/Q3 Progress.md`) plus the tables the
lead approved on 2026-12-11 (D17). Approved by the lead through ADR 0020. Marked `# v2.0` in the
code. Old tables (Library, coins, chat lesson mode) stay until WP20.

| Change | Why |
|---|---|
| New tables `books`, `book_members`, `assets`, `asset_versions`, `asset_links` + schemas `Book`, `BookCreate/Update`, `BookMember(Create)`, `Asset`, `AssetCreate/Update`, `AssetVersion`, `AssetLink(Create)` | Books of assets replace the Library; sharing roles; version history (30 days); arrows incl. prerequisites; trash via `deleted_at` |
| Per-format asset content: `TextContent`, `QuizContent` (`QuizAssetItem`), `ComparisonContent` (`ComparisonPanel`, `reference_panel`), `FlashcardContent` (`FlashCard`), `ImageContent`, `VideoContent`, `LinksContent`, union `AssetContent` (discriminator `format`) | "Each format must be easy for other algorithms to read" (Asset note); validators: 2–4 panels, video needs a file or a link |
| `AssetMeasure`, `UserRating`, `AssetSourceRef`, `AiNote`, `BoardState` (`BoardPosition`, `BoardCluster`) | A01/A10/A21 results on the asset; citations; the AI column; whiteboard layout |
| New tables `star_events`, `answer_logs`, `mastery_states` + `StarEvent`, `AnswerLog(Create)`, `MasteryState` | A15 stars (never deleted); one log for every graded answer (seam S7); A08 BKT + Elo per topic. **Named `MasteryState`** because `TopicMastery` is taken by v1.2 (`GET /progress/topics`); topic = source asset (D17) |
| New tables `referee_logs`, `butler_actions`, `study_time_events` + schemas | A17 referee log (hidden), A20 undo log, A22 minutes |
| New tables `lectures`, `lecture_units`, `lecture_lessons`, `quiz_sessions`, `review_cards` + schemas | Lecture module; Quiz game sessions of 15; FSRS cards (D17) |
| Enums `BookStatus`, `BookSource`, `BookRole`, `AssetFormat`, `AssetOrigin`, `ChangedBy`, `LinkKind`, `StarAction`, `AnswerSource`, `Certainty`, `AnswerFlag`, `RefereeOutcome`, `ButlerActionStatus`, `StudyTimeSource`, `SessionKind`, `TaskLinkStatus`, `LectureScope`, `LectureLessonStatus`, `QuizMode`, `QuizSessionStatus`, `CardState` | Stored as strings. `LectureLessonStatus` / `QuizAssetItem` avoid v1.17's `LessonStatus` / `QuizItem` |
| `User.ai_enabled` (+ `UserPublic`, `UserUpdate`) | The No-AI switch (D10) |
| `Course.unsorted` | The default "Unsorted" Course |
| `StudyPreferences.rest_weekdays`, `rest_dates`, `spare_share` (+ update) | R6 rest days, R34 spare room |
| `Task.description`, `book_id`, `asset_ids`, `link_status`, `link_confidence`; `TaskCreate/Update` | A06 task ↔ Book link; the student can link or unlink by hand |
| `StudySession.task_id` now optional, + `kind`, `book_id`, `asset_id`, `lesson_id`, `rules_broken` | Missions for Books, assets, lessons, reviews, cram (R20–R21d); R53 |
| `StudyPlan.changes` (`PlanChange`), `rules_broken` | R44 automatic replans say what moved |
| `StoredFile.book_id`; `Chunk.file_id` optional + `asset_id` | The original file stays with its Book; A19 indexes assets |
| `ExamSettings.target_level`; `Exam.source_book_ids`, `source_asset_ids`, `level`, `star_value`, `felt_level` | Exams from Books; A09 difficulty and stars |
| `Question.exam_id` optional + `asset_id`, `book_id`, `difficulty_elo`, `gen_confidence` | Question bank for the Quiz game; topic = asset; A08/A09 Elo; A07 confidence |
| `Notification.opened_at` | A23 learns which hours get opened |

Upgrading a local SQLite file made by `init_db()` (no `alembic_version` table): either delete
`data/studymate.db`, or run `alembic stamp bebb83125cdf` then `alembic upgrade head` (the
three columns that became nullable need the migration; `init_db()` only adds columns).

## v1.24, 2026-11-30 (Khoa, M4, with Claude Code): save a course written from the web

From Khoa's chat test (B1: "hãy lên mạng soạn cho mình một giáo trình để học" got one search
and "không thể soạn trọn một giáo trình"). Additive, no table change: an action card's payload is
already a JSON dict. Marked `# v1.24` in the code (numbered v1.23 in the PR; renumbered by the lead at merge because v1.22 was taken). The feature is in the next PR
(`m2/cht-16-web-course`). **Needs the lead's review.**

| Change | Why (use case) |
|---|---|
| `ActionType.course_save` | The chat writes a course (chapters, key points, examples, [W] links) from several web searches and shows it with a "Save to Library" card. Payload: `title`, `file_name`, `folder` ("Giáo trình tự soạn"), `markdown`, `sources`. Nothing is stored until the student presses the button (AGENTS.md 6.9); the page then uploads the Markdown through the existing `POST /files`, so it can be learned with the lesson mode like any file (CHT-16, IDEA-001) |

## v1.23, 2026-11-30 (Khoa, M4, with Claude Code): OpenDocument slides

From Khoa's chat test (a lecture saved as `.odp` from LibreOffice Impress was refused with
`415 FILE_TYPE_NOT_ALLOWED`). Additive, no table change: `StoredFile.file_type` is already a
string. Marked `# v1.23` in the code (numbered v1.22 in the PR; renumbered by the lead at merge). The parser is in the next PR (`m2/lib-02-odp`); this one
only allows the type. **Needs the lead's review.**

| Change | Why (use case) |
|---|---|
| `ALLOWED_FILE_TYPES` + `"odp"` | Students who use LibreOffice (free, common on school PCs) can upload slides without converting them to `.pptx` first; read with the standard library (`zipfile` + `content.xml`), no new dependency (LIB-01, LIB-02) |

## v1.22, 2026-11-29 (Khôi, lead): schedule drafts from chat, side chats

For the lead's bug reports of 2026-11-29: a date change asked in chat redid the whole plan, and
there was no side chat. Additive: one nullable column `conversations.parent_id`, added by
`init_db` on start (old databases get a plain integer column without the foreign key; the service
deletes side chats with their main chat). Marked `# v1.22` in the code.

| Change | Why (use case) |
|---|---|
| `ActionType.schedule_draft` and `ScheduleDraft` (`op`, `task_id`, `session_id`, `title`, `task_patch: TaskUpdate`, `session_patch: SessionUpdate`) | A small change asked in chat (move one session, new deadline, done, priority, skip) is shown on the schedule at once as a draft with Undo, and is written only when the student presses Save, which sends the patch to the normal `PATCH /tasks/{id}` or `PATCH /sessions/{id}` (`DELETE` for a skip). Replaces the full plan preview for single edits (CHT-02, ADR 0019) |
| `ChatTaskIntent.task_id`, `.session_id`, `.start`, `.question` | The AI reads the message against the student's own task and session list and answers with ids, a start time and, when unclear, one question; code checks every id and time (CHT-02, ADR 0019) |
| `Conversation.parent_id` + column `conversations.parent_id`; `ChatSend.side_of` | A side chat is a conversation that belongs to a main conversation: it reads the main chat as context, never moves its lesson, is hidden from the conversation list and is deleted with its main chat (CHT-19) |

## v1.21, 2026-11-28 (Agent for Khôi, lead): AI provenance and lesson moves

From the teaching-quality trace (`docs/agents/teaching-trace-2026-11-28.md`, branch
`lead/cht-14-teaching-quality`), asked by the lead. Additive, no table change: both are response
or LLM-output shapes and are never stored. Marked `# v1.21` in the code. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `AiCallTrace` (`step`, `tier`, `provider`, `fallback`, `ok`) and `Response.ai_calls: list[AiCallTrace]` | "Why this answer?" shows which provider and tier answered every AI call of the answer and whether a hard step fell back, so the lead can see Claude is used without the Anthropic console (CHT-11, ADR 0016) |
| `LessonMove` (`answer`, `deeper`, `simpler`, `example`, `next`, `back`, `goto`, `quiz`, `side`) and `LessonMoveGuess` (`move`, `confidence`) | A free-form message inside a lesson is read as a move, rules first and then the AI (`protocols/lesson_move.md`): "explain in detail" teaches deeper, "next part" goes on instead of ending the lesson (CHT-17) |

## v1.20, 2026-11-28 (Agent for Khôi, lead): verdict of the AI file scan

For the AI check of the upload safety scan (LIB-03), approved by the lead. Additive, no table
change: the verdict is an LLM output model and is never stored. Marked `# v1.20` in the code.
**Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `InjectionVerdict` (`verdict`: `"attack"` or `"benign"`, `reason`) | One cheap AI call per borderline passage returns it; the passage is flagged when the verdict is `attack`. The reason is kept out of answers and only used in the SafetyEvent detail (LIB-03) |

## v1.19, 2026-11-28 (Agent 1 for Khôi, lead): the pending unit quiz

For CHT-17 (lesson tab and unit quizzes). Additive: two nullable columns on `lesson_states`,
added by `init_db` on start. Marked `# v1.19` in the code. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `LessonState.pending_quiz: UnitQuiz \| None`, `LessonState.pending_quiz_id` + columns `lesson_states.pending_quiz`, `lesson_states.pending_quiz_id` | A unit quiz is shown as a `unit_quiz` part without its answers; the answers wait on the server until `POST /chat/lessons/{id}/quiz` grades them by code, then they are cleared (CHT-17) |

## v1.18, 2026-11-28 (Agent 3 for Khôi, lead): chunk ids are never reused, chat scene switch

Branch `lead/schema-chunk-ids`, stacked on v1.17: one table option in `tables.py` and one new
preference field. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `ChunkRow.__table_args__ = {"sqlite_autoincrement": True}`: `chunks.id` is `INTEGER PRIMARY KEY AUTOINCREMENT` | SQLite gave a new row the highest id + 1, so after a file was deleted or re-processed its chunk ids came back for another file. A question or an attempt's copy that still named a deleted chunk then opened the wrong passage instead of "source no longer available" (LIB-07, EXM-10, EXM-21; found while fixing BUG-08/BUG-10) |
| `src/db.py` `ensure_chunk_autoincrement()`, called by `init_db` after `_add_missing_columns` | Upgrade path for an existing `data/studymate.db`: the `chunks` table is rebuilt once with the same rows and ids, foreign keys off meanwhile (questions keep `source_chunk_id`), index recreated; the FTS index is keyed by chunk id and stays valid. Tried on a copy of a real local database: 74 chunks and 35 question links kept, `foreign_key_check` empty, FTS integrity check passes. Ids deleted before the upgrade can still come back once (SQLite never stored them) |
| `StudyPreferences.chat_backdrop` (bool, default `true`), `StudyPreferencesUpdate.chat_backdrop` (`null` refused); column `study_preferences.chat_backdrop` | The aquarium scene behind the chat is switched on or off on the account instead of only on the device (Agent 2's `useChatBackdrop`, SET-07). `init_db` adds the column to an older database with `DEFAULT 1`, so existing accounts keep the scene on |
## v1.17, 2026-11-28 (Agent 1 for Khôi, lead): teaching protocols, aquarium scene, PATCH validation

One schema PR for the three-agent project (branch `lead/schema-teaching-protocols`). Design:
`docs/agents/agent1/` on Agent 1's branch (approved 2026-11-27 with the lead's answers). Use cases:
ACC-12 (learner level), CHT-17 (lesson tab), CHT-18 (answer or learn?), LIB-14 (code files),
LIB-15 (diagram reading), SET-07 (aquarium scenes); bugs BUG-03, BUG-04, BUG-16 from Agent 3's
bug list. Marked `# v1.17` in the code. **Not reviewed yet.**

Database: additive only. New nullable or defaulted columns are added by `init_db` on start
(`_add_missing_columns`); two new tables are created. Checked on a database with the new columns
dropped: old users read `learner_level = None`, old preferences `aquarium_scene = lively`, old
messages `parts = []`, and `lesson_states` / `lesson_answers` appear. Most new models are not used
by any endpoint yet (the orchestrator PR comes after Agent 3's handler fixes), so they are not in
the OpenAPI types until then.

| Change | Why (use case) |
|---|---|
| `LearnerLevel` (primary / middle / high / university), `LevelSource` (inferred / student); `User`/`UserPublic` `.learner_level`, `.learner_level_source`; `UserUpdate.learner_level`; columns `users.learner_level`, `users.learner_level_source` | The AI infers the level from what the student posts and the student corrects it with a chip; a student's choice is never overwritten (ACC-12). `PATCH /auth/me {learner_level}` sets the source to `student` |
| `LevelGuess {level, confidence, evidence}` | Output of `infer_level.md` (ACC-12) |
| `AquariumScene` (lively / calm / off); `StudyPreferences.aquarium_scene` (default `lively`), `StudyPreferencesUpdate.aquarium_scene`; column `study_preferences.aquarium_scene` | Agent 2's animated scene, stored on the account (SET-07) |
| `CODE_FILE_TYPES` (py, js, ts, jsx, tsx, java, c, h, cpp, hpp, cs, go, rs, kt, php, rb, sql, sh) added to `ALLOWED_FILE_TYPES` | Code files in the library (LIB-14). Read as plain text pages for now (`library/parsing.py`); chunking by lines comes with the library PR. The frontend accept lists are unchanged until then |
| `ChunkKind` (text / slide / code / image_ocr / figure); `Chunk.kind`, `.line_start`, `.line_end`; columns on `chunks` | Code chunks keep their line range (LIB-14); text read from pictures inside files is marked `figure` (LIB-15) |
| `UrgencyLevel`, `UrgencyWindow`, `UrgencySource`, `Urgency`, `EffortEstimate` | Urgency is computed by code from the planner; the AI may only estimate effort as an input |
| `ProtocolCard`, `ProtocolChoice` | Which teaching protocol code chose, for logs and CHT-11 |
| `UnitTerm`, `CheckQuestion`, `SubUnit`, `Unit`, `UnitPlan` | The lesson plan as a tree (units → sub-units with `est_minutes`), shown in the lesson tab (CHT-17) |
| `QuizItem` (no essays), `UnitQuiz`, `CramPoint`, `CramPlan` | Unit quizzes and the near-deadline drill |
| `Integrity` (graded / practice / unknown), `LearnIntent` (answer_now / learn), `SubGoal`, `SolvePlan`, `SolveVerdict`, `SolveCheck` | Guided solving; when integrity is unclear the student is asked "answer now or learn?" (CHT-18). Graded work is never solved in full |
| `AuditVerdict`, `AuditProblem`, `QuestionAudit`, `AuditBatch` | Second AI pass on generated questions and keys (EXM-03) |
| `ScheduleQuestion`, `RevisitOffer` | Questions-only scheduling and revisit offers (CHT-02, ADR 0008) |
| `LessonKind`, `LessonStatus`, `LessonFocus`, `UnitStatus`, `UnitProgress`, `LessonState` + table `lesson_states` (FK users and conversations, `ON DELETE CASCADE`) | The plan and progress of a lesson, cram or solve session; deleting the chat deletes it (CHT-17) |
| `LessonAnswer` + table `lesson_answers` (FK `lesson_states`, `ON DELETE CASCADE`) | Graded unit-quiz answers count toward topic mastery and readiness (PRG-02, PRG-05); the progress service reads them in a later PR |
| `TermStatus`, `TermView`, `TextPart`, `TermBlockPart`, `UnitProgressPart`, `QuizItemPublic`, `UnitQuizPart`, `ActionPart`, `SlotView`, `RevisitOfferPart`, `ChoicePurpose`, `ChoiceOption`, `ChoicesPart`, `HelpContact`, `SafetyBannerPart`, the `MessagePart` union (discriminator `kind`) | Typed blocks of a chat answer (CHT-17, CHT-18, ACC-12) |
| `Response.parts`, `Message.parts` (NULL in old rows reads as `[]`), column `messages.parts` | Parts are sent and re-rendered when a chat is reopened (CHT-17). Nothing produces parts yet |
| `ChoiceAnswer`; `ChatSend.choice`, `Request.choice` | A pressed chip sends its value, not only its label (CHT-17, CHT-18, ACC-12) |
| `ChatStreamStep` + `planning_lesson`, `running_tool`, `checking_answer`, `rewriting`; `ChatStreamEvent.tool` | "Thinking" and "tool running" states while streaming (CHT-17) |
| `LessonFileRef`, `SubUnitView`, `UnitView`, `SubGoalView`, `LessonView`; `QuizAnswerIn`, `QuizSubmit`, `QuizItemResult`, `QuizResult` | The lesson tab's tree and unit-quiz grading (CHT-17); endpoints come with the orchestrator PR |
| `ActionType.session_create` | One new study session through a confirm card (`POST /sessions` exists) |
| `RubricScore.evidence` (optional, default "") | The student's own words behind an essay criterion score, checked by code; builds on Khoa's EXM-24 grading (EXM-24) |
| `UserUpdate`, `StudyPreferencesUpdate`, `CourseUpdate`, `ConversationUpdate`: `null` rejected (422) for fields whose column is NOT NULL; nullable fields still accept `null` to clear them | BUG-03: `{"name": null}` reached the database and failed with 500 (ACC-07, SET-01, SET-02, CHT-08) |
| `TaskUpdate.deadline` and `ChatTaskIntent.deadline` must carry a time zone | BUG-04: a naive date crashed `PATCH /tasks` and the chat with 500 (SCH-08, CHT-02). A naive AI date now fails validation, so `generate_json` retries and then the rules decide |
| `StudyPreferencesUpdate`: `preferred_end` must be after `preferred_start` when both are sent | BUG-16: an inverted window was saved and then ignored (SET-02). A body with only one end must be checked against the stored value in the service |

## v1.16, 2026-11-25 (Phong, M2): course & label on class and busy slots

Additions only: two nullable columns on `free_slots` (`course_id` FK → `courses.id` `ON DELETE SET NULL`, `label`), added automatically by `init_db` on start; existing slots keep `NULL` and display the default kind name. Marked `# v1.16` in the code. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `FreeSlotCreate.course_id`, `FreeSlotCreate.label` (inherited by `FreeSlot`) + columns `free_slots.course_id`, `free_slots.label` | Show the course name/color and optional room/note on class blocks, and an optional label on busy blocks (SCH-03, SCH-13) |
| `FreeSlotUpdate {course_id?, label?}` | PATCH body for `/api/v1/free-slots/{id}` to edit a class or busy block directly from the calendar (SCH-03) |

## v1.15, 2026-11-26 (Quan, M3; reviewed by the lead): cheat sheet, review reminder, no shared library

For LIB-08 (cheat sheet), LIB-05 (review reminder) and [ADR 0015](decisions/0015-drop-shared-library.md).
These changes came inside the feature PR #46, not in a separate schema PR; the lead reviewed and
accepted them there. Two nullable columns on `files`, added by `init_db` on start (old rows: no
cheat sheet, `last_opened_at` NULL); no table dropped, no column changed. Tried on a database made
by the v1.14 code (27 tables): row counts unchanged, `PRAGMA integrity_check` and
`foreign_key_check` pass, a second start changes nothing. Marked `# v1.15` in the code where a
field changed meaning.

| Change | Why (use case) |
|---|---|
| `StoredFile.last_opened_at` + column `files.last_opened_at` (now on new rows) | When the student last opened the file, set by `POST /files/{id}/open` (LIB-05) |
| `StoredFile.needs_review` (computed by `StoredFileRow.needs_review`, not stored): ready and more than 7 days since opened, or since upload when never opened | Files to look at again are listed first. Old rows have no `last_opened_at`, so on the first start every file older than 7 days is flagged at once (accepted by the lead) |
| `StoredFileRow.cheat_sheet` (internal JSON column) | The stored `FileCheatSheet`, made on upload or the first time the tab opens (LIB-08) |
| `FormulaItem {name, latex, description, page}`, `TermItem {term, definition, page}`, `FileCheatSheet {file_id, formulas, terms}`, `FileCheatSheetUpdate {formulas?, terms?}` | `GET` / `PATCH /files/{id}/cheat-sheet` (LIB-08) |
| `FileAnalysis {tags, formulas, terms}` | One AI call on upload gives the tags and the cheat sheet (LIB-08), validated like every `generate_json` result |
| Comments only: `StoredFile.user_id` is always the owner; `source` and `license` are unused | ADR 0015 drops the shared library (`user_id = None`); the columns stay so no table is rebuilt on the live database |

## v1.14, 2026-11-26 (Khoa, M4): chat answers that appear while they are written

For CHT-01 / [ADR 0014](decisions/0014-chat-streaming.md): the chat waited 5–15 s and then
showed the whole answer at once. Additions only, no table change (events are never stored; the
final `Response` is stored exactly as from `POST /chat`). Marked `# v1.14` in the code. **Needs
the lead's review** (`Response` is the lead's).

| Change | Why (use case) |
|---|---|
| `ChatStreamKind` (status, delta, replace, done, error) | The five kinds of event `POST /chat/stream` sends (CHT-01) |
| `ChatStreamStep` (understanding, searching_files, searching_web, writing) | "Đang tìm trong tài liệu…" while nothing is written yet |
| `ChatStreamEvent {kind, step, text, code, response}` | One Server-Sent Event; `done` carries the same `Response` as `POST /chat`, so the chat page keeps one code path for sources, cards and feedback |

## v1.13, 2026-11-26 (Khoa, M4): AI usage outside chat

For SET-05: the "AI usage" section counted only chat, so exams, file summaries and task parsing
used tokens the student never saw. Additions only: one new table `ai_usage_logs` (created by
`init_db`), two new list fields on `AiUsage` with empty defaults. Chat requests stay in
`request_logs` (it needs a conversation). Marked `# v1.13` in the code. **Needs the lead's
review** (`AiUsage` was added in v1.12, also waiting).

| Change | Why (use case) |
|---|---|
| `AiFeature` (chat, exam, library, planner) | Which part of the app used the AI, so the student sees where the tokens went (SET-05) |
| `AiUsageLog {id, user_id, feature, provider, llm_calls, tokens_in, tokens_out, created_at}` + `AiUsageLogRow` → table `ai_usage_logs` (deleted with the user) | One row per AI-using action outside chat (generate an exam, grade an essay, summarize a file …), with no text of the request (R7) |
| `AiFeatureUsage {feature, requests, tokens_in, tokens_out}`, `AiUsage.today_by_feature`, `AiUsage.last_7_days_by_feature` | The per-feature table under the per-service table on the Settings page |
| `AiProviderUsage` comment: rows now include every feature, not only chat | The per-service totals add both tables |

## v1.12, 2026-11-25 (Khoa, M4): AI usage per request

For SET-05 ("shows what is sent to the AI"): the Settings page shows how many tokens the
student's chats used today and in the last 7 days, per AI service, next to the free limits.
Additions only: three columns on `request_logs`, added by `init_db` on start (old rows: NULL
provider, 0 tokens). Marked `# v1.12` in the code. **Needs the lead's review** (`RequestLog` is
the lead's).

| Change | Why (use case) |
|---|---|
| `RequestLog.provider`, `tokens_in`, `tokens_out` + the same columns on `RequestLogRow` | Which service answered a chat request and how many tokens it reported, so usage can be summed per day (SET-05) |
| `AiProviderUsage {provider, requests, tokens_in, tokens_out, tokens_per_minute}` | One service's row in the Settings section, with its known free tokens-per-minute limit (Groq 8000) |
| `AiUsage {today, last_7_days}` | Output of `GET /settings/ai-usage` |

## v1.11, 2026-11-23 (Khoa, M4): the student's own AI key

From IDEA-005 / [ADR 0012](decisions/0012-user-ai-key.md). Additions only: one new table
`user_ai_keys` (created by `init_db`), no change to existing tables. Marked `# v1.11` in the code.
**Not reviewed yet** (it belongs next to `User` / `StudyPreferences`, the lead's).

| Change | Why (use case) |
|---|---|
| `AiKeyProvider` (openai, openrouter, anthropic, gemini, groq, mistral, deepseek), `AiKeyStatus` (ok, failed) | Which OpenAI-compatible service the key is for, and whether its last test answered (IDEA-005) |
| `AiKeyCreate {provider, api_key, model?}`, `AiKeyUpdate {model}` | Save a key (tested first, stored only if it works); pick another model of the same key |
| `AiModelOption {id, score}` | The models the key can use, ranked 0–100 by code from the model's name, strongest first |
| `AiKeyPublic {provider, model, key_hint, status, message, models, checked_at}` | What the Settings page shows; the key itself is never returned (only its last 4 characters) |
| `UserAiKeyRow` → table `user_ai_keys` (one row per user; key stored as a Fernet token, deleted with the user) | Keep the key between visits without storing it in plain text (R7) |

## v1.10, 2026-11-23 (Khoa, M4): web search answers

From IDEA-001 Phase 5 / [ADR 0011](decisions/0011-web-search.md). Additions only. One new
nullable JSON column `messages.web_sources`, added by `init_db` on start; rows saved before have
NULL, read as `[]`. Marked `# v1.10` in the code. **Not reviewed yet** (`Route` and `Message` are
the lead's).

| Change | Why (use case) |
|---|---|
| `Route.web` | "tìm trên mạng / search online …" is answered from web search results, not refused or sent to another handler (IDEA-001 Phase 5) |
| `WebSource {title, url, snippet}` | One web result shown as a link chip under the answer, kept apart from file `Source` chips (file id and page) |
| `Response.web_sources`, `Message.web_sources` + `MessageRow.web_sources` (JSON) | Send the links with the answer and show them again when a chat is reopened |

## v1.9, 2026-11-21 (Khoa, M2): guided tutor mode flag

From CHT-14 / [ADR 0009](decisions/0009-guided-tutor.md). One field on two request shapes, no
table change (the flag is not stored; the chat page keeps the toggle). Marked `# v1.9` in the
code. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `ChatSend.guided`, `Request.guided` (bool, default false) | "Học từng bước" toggle: the answer teaches one step at a time, asks before revealing a full solution, and may read the last 6 messages of the conversation (CHT-14) |

## v1.8, 2026-11-20 (Khoa, M2): chat actions on tasks and study sessions

From the CHT-02 extension (ADR 0008): the chat can propose changes to existing tasks and
sessions, always as a card the student confirms. Additions only, no table change (action cards
are stored inside `messages.action` as JSON, `ChatTaskIntent` is never stored). Marked `# v1.8`
in the code. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `ActionType.task_update`, `task_delete`, `session_change`, `task_pick` | Confirm cards for "lab 3 is done", "move the deadline", "delete the task", "move/skip tonight's session", and a picker when several tasks match (CHT-02, SCH-06, SCH-08, SCH-09) |
| `ChatActionOp`, `ChatTaskIntent {op, target, deadline, on_date, priority}` | What a message asks to change, from rules first and `generate_json` only for unclear messages (CHT-02, R5) |

## v1.7, 2026-11-20 (Khoa, M2): `Route.general` for short general questions

From [ADR 0006](decisions/0006-general-questions-carve-out.md) / IDEA-001 Phase 3. One addition,
no table change (routes are stored as their string value in `messages.route` and
`request_logs.route`). Marked `# v1.7` in the code. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `Route.general` | A short, harmless question that is not about studying ("what day is it?") gets a brief real answer instead of a decline; cheating and harmful requests still use `decline` (CHT-05) |

## v1.6, 2026-11-15 (Khoa, M2): essays, rule-first grading, coins, shop and the penguin mascot

From [IDEA-003](ideas.md), the lead's feedback on IDEA-002. Additions only, except two wider
limits (`AnswerSubmit.answer` 2000 → 8000, `QuestionCreate.correct_answer` and
`QuestionResolve.correct_answer` 500 → 4000) and `Answer.credit`, which now also allows 0.25 and 0.75.
Marked `# v1.6` in the code. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `QuestionType.essay`; `RubricCriterion {name, weight}`; `Question.rubric`, `GeneratedQuestion.rubric`, `QuestionCreate.rubric`, `QuestionUpdate.rubric`, `QuestionReview.rubric` (+ column `questions.rubric`) | Essay questions with a marking scheme (EXM-24) |
| `CREDIT_STEPS` (0, 0.25, 0.5, 0.75, 1) for `Answer.credit` | Rubric-weighted essay credit (EXM-24) |
| `RubricScore`, `Answer.rubric_scores`, `EssayGrade` (LLM output) | Score per criterion; code adds them up by weight (EXM-24) |
| `GradedBy` (rules / ai / fallback), `Answer.graded_by` | Show who decided a free-text grade; rules first, AI only for unclear cases (EXM-09) |
| `Answer.hidden_options`, `FiftyFifty`, `FiftyFiftyRequest` | 50/50 hint in practice (PRG-07) |
| `CoinReason`, `ItemKind`, `SkinSlot`, `ShopItem`, `OwnedItem`, `CoinEvent`, `Wallet`, `Shop`, `PurchaseCreate`, `EquipUpdate`; tables `wallets`, `coin_events`, `owned_items` | Coins, answer streak, shop, penguin outfits (PRG-06, PRG-07, PRG-08) |
| `AttemptReward`, `AttemptPublic.reward` (+ column `attempts.reward`) | Coins earned by one submitted attempt (PRG-06) |

## v1.5, 2026-11-14 (Khoa, M2): practice mode, verified questions, real exam, readiness

From [IDEA-002](ideas.md). Additions only, except `AttemptResult.attempt`, which is now `AttemptPublic`.
Marked `# v1.5` in the code. **Not reviewed yet.**

| Change | Why (use case) |
|---|---|
| `AttemptMode` (practice / exam / survival), `Attempt.mode` (+ column `attempts.mode`, default practice) | Three ways to take an exam (EXM-16, EXM-18, EXM-23) |
| `Attempt.questions` (+ column `attempts.questions`), new `AttemptPublic` without it; every endpoint returns `AttemptPublic` | Each attempt keeps its own copy of the questions, so edits never change an old result and the real exam can ask reworded text; the copy holds answers, so it never leaves the server (EXM-16, EXM-18) |
| `QuestionStatus` (unverified / verified / reported / rejected), `Question.status` (+ column) | Answers stay hidden until seen in practice; the real exam asks only verified questions (EXM-16, EXM-17) |
| `ReportReason`, `Question.report_reason`, `Question.original_answer` (+ columns) | Why a question was reported; the first answer is kept when it is fixed (EXM-17) |
| `Question.variants` (+ column) | Reworded texts that passed the checks, reused by later real exams (EXM-18) |
| `Answer.sure`, `AnswerSubmit.sure` | Sure or guessing mark (EXM-19) |
| `Answer.reported` | A reported question is left out of the score (EXM-17) |
| `Exam.question_count`, `Exam.verified_count` (computed in SQL, no column) | Exam cards showed `settings.num_questions`, which is wrong after deletes and for retry exams |
| `QuestionReview` | Review list: `correct_answer` and `explanation` are null while a question is unverified (EXM-16) |
| `AttemptCreate {mode}` | Body of POST /exams/{id}/attempts |
| `AnswerFeedback {attempt, question, lives_left}` | POST /attempts/{id}/check (EXM-16, EXM-23) |
| `QuestionReport`, `ResolveAction`, `QuestionResolve`, `AnswerCheck`, `AnswerProposal` | Report, AI re-check (LLM output + response) and resolve (EXM-17) |
| `Reworded`, `RewordedBatch` | Validated LLM output when rewording questions (EXM-18) |
| `CertaintyMatrix`; `AttemptResult.certainty / best_streak / record_streak / lives_left` | Sure/guess result and three-lives streaks (EXM-19, EXM-23) |
| `WeakExamCreate` | Body of POST /exams/weak-topics (EXM-20) |
| `CourseReadiness` | GET /progress/readiness (PRG-05) |
| `Difficulty.medium` (order now easy, medium, hard, mixed) | Four difficulty levels in the exam form (EXM-02) |
| `WhyRequest`, `WhyText` (LLM output), `WhyExplanation`; internal column `questions.why_cache` (not in the schema, cleared when the question's text, options, answer or explanation change) | "Why?" answered in place, each explanation written once (EXM-22) |

## v1.4, 2026-11-08: customizable class buffer and daily rest intervals

| Change | Why (use case) |
|---|---|
| `RestInterval {start, end}` | Model representing customizable daily rest intervals (e.g. 11:00-13:00, 17:00-19:00) with `end > start` validation |
| `StudyPreferences.class_buffer_hours: float` (default `2.0`, 0-6h) | Configurable buffer gap around registered class times in auto-scheduling (SET-02) |
| `StudyPreferences.daily_rest_intervals: list[RestInterval]` | Configurable rest windows excluded from auto-planning (SET-02) |
| `StudyPreferencesUpdate` updated with `class_buffer_hours`, `daily_rest_intervals` | PATCH body for updating study preferences (SET-02) |

## v1.3, 2026-11-07: manual calendar session management

| Change | Why (use case) |
|---|---|
| `SessionCreate {task_id, on_date, start, end, locked}` | Manually create individual study sessions directly from the calendar |

## v1.2, 2026-10-26 (lead): exam I/O and progress views

Additions only; nothing renamed or removed. Marked `# v1.2` in the code.

| Change | Why (use case) |
|---|---|
| `GeneratedQuestionBatch {questions}` | One validated LLM call per batch of questions instead of one call per question (EXM-03) |
| `QuestionCreate` | Write your own question (EXM-05) |
| `ShortAnswerGrade {credit, reason, confidence}` | Validated LLM output for short-answer grading (EXM-09) |
| `DayProgress`, `WeekProgress` (+ `streak_days`) | Planned vs actual hours, streak (PRG-01, DSH-06) |
| `TopicMastery` | Topic grid, `accuracy=None` below 3 answers (PRG-02) |
| `CourseProgress` | Course cards (PRG-03) |
| `QuickAdd {text}`, `ParsedTasks {tasks, question}` | Quick add and plan by chat: parsed tasks or one clarifying question (DSH-05, CHT-02) |
| `StudySuggestion` | "What should I study now?" (DSH-03) |
| `User.save_chat_history` (+ `UserPublic`, `UserUpdate`, column `users.save_chat_history`) | Privacy toggle (SET-05) |
| `NotificationPreferencesUpdate` | PATCH body without `user_id` (SET-04) |
| `EmailChange {new_email, password}` | Email change needs the password (ACC-07) |
| `AccountDelete {confirm}` | Delete my data after typing DELETE (ACC-10) |
| `ALLOWED_FILE_TYPES` + png/jpg/jpeg/webp, `IMAGE_FILE_TYPES`, `StoredFile.ocr_confidence` (+ column), `OcrResult {text, confidence}` | Photos of handwritten notes read by Gemini (LIB-13) |
| `Response.decided_by` | Show rules vs LLM in the "Why this answer?" panel (CHT-11) |

## v1.1, 2026-10-25 (lead): initial implementation of Schemas.pdf v1.0

All v1.0 models and fields are kept with the same names. Additions are marked `# v1.1` in the code.

| Change | Why (use case) |
|---|---|
| Plain-string fields → enums: `Language`, `Theme`, `Difficulty`, `MessageRole`, `FeedbackReason`, `NotificationType` | Only listed values were allowed anyway; enums make that checked |
| `Response.action: dict` → `ActionCard {type, payload}` + `ActionType` enum | Frontend needs to know which card to render (CHT-02, EXM-15, DSH-05) |
| `User`: `school_year`, `study_goal`, `weekly_target_hours`, `onboarding_done`, `is_demo` | ACC-06 step 3, ACC-07, returning users skip onboarding, ACC-08 |
| `UserPublic` | API must never return `password_hash` |
| `StudyPreferences`: `preferred_start`, `preferred_end` | SET-02 "preferred study times" |
| `NotificationPreferences` (new) | SET-04 |
| `Task`: `optional`, `created_at` | SCH-05 "mark a task optional" |
| `StudySession.score` | SCH-11 shows the score with the reason |
| `StudyPlan.accepted` | SCH-04 preview vs accepted plan |
| `StoredFile`: `course_id`, `error`, `page_count` | Chunk metadata "course" (R3); "No text found" (LIB-02) |
| `Chunk`: `chunk_index`, `flagged` | Order inside a file; LIB-03 per-passage flag |
| `Source.snippet`, `SearchHit` | CHT-03 highlight; LIB-06 result rows |
| `Question`: `position`, `topic`; validator for MC/TF | EXM-08 per-topic score, PRG-02; EXM-03 checks |
| `Exam`: `course_id`, `status` + `ExamStatus` | Exam cards show course; EXM-03 "saved as draft" |
| `Answer`: `flagged`, `grade_reason` | EXM-06 flag; EXM-09 one-line reason |
| `Request.explain_level` + `ExplainLevel` | CHT-10 |
| `Response`: `quick_replies`, `conversation_id`, `message_id` | CHT-04 chips; CHT-09 feedback needs the message id |
| `Message.action`, `Notification.dedupe_key` | Re-render cards; NTF-02 no duplicates |
| `RouteDecision`, `RequestLog`, `SafetyEvent`, `SafetyKind` | R5 routing evidence, R8 evaluation logs, R7 red-team log |
| Input models: `UserCreate/Update`, `LoginRequest`, `CourseCreate/Update`, `FreeSlotCreate`, `TaskCreate/Update`, `SessionUpdate`, `FolderCreate`, `StoredFileUpdate`, `ExamCreate`, `AnswerSubmit`, `ChatSend`, `ConversationUpdate`, `StudyPreferencesUpdate`, `PasswordForgot`, `PasswordReset`, `QuestionUpdate` | API bodies; "never invent data shapes" covers inputs too |
| View models: `TodayView`, `DeadlineInfo`, `RiskLevel`, `PageText`, `FileSummary`, `PagedItem`, `StorageUsage`, `QuestionPublic`, `TopicScore`, `AttemptResult`, `GeneratedQuestion` | Endpoint outputs in docs/api.md; `QuestionPublic` hides answers during an exam |
| Validators: free slot (exactly one of weekday/on_date, end > start), task deadline in future + timezone, credit ∈ {0, 0.5, 1}, rating ≠ 0, file type allowed, hex color | Rules from the spec, checked automatically |
| All models extend `Schema` (`from_attributes=True`, `extra="forbid"`) | Convert from DB rows; reject unknown fields |

Not yet defined (owners add them by schema PR before building): `WeekProgress`, `TopicMastery`,
`CourseProgress` (PRG-01..03), flashcards (EXM-14), highlights/notes (LIB-12).
