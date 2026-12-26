---
tags: [plan, removal]
---
# Removed features

Decided by the lead (2026-12-10). Paths checked in the code on 2026-12-10.

| Removed | Where it lives today | Replaced by |
|---|---|---|
| Coins, coin events, wallet | `src/progress/rewards.py`, `src/progress/shop.py`, `WalletRow`, `CoinEventRow` in `src/models/tables.py`, `frontend/src/components/CoinBadge.tsx`, `frontend/src/pages/exams/RewardCard.tsx` (shows coins) | [[Star]], [[A15 Star rewards]] |
| Shop, boosts (streak shield, double coins, 50/50), skins | `src/progress/shop.py`, `OwnedItemRow`, `frontend/src/pages/shop/` | — |
| Penguin mascot and aquarium | `frontend/src/components/Mascot.tsx`, `MascotCard.tsx`, `frontend/src/components/aquarium/`, `frontend/src/pages/shop/`; the mascot also appears in `AppShell.tsx`, sign-in/up and password pages, landing, onboarding, dashboard, settings, chat thread | — |
| Answer-streak coin bonus | `src/progress/rewards.py` | Daily streak in [[Q3 Progress]] |
| Best streak in exam survival practice | `src/exams/grading.py` (`best_streak`), exam result screens | — (decided 2026-12-10) |
| Replan preview + "Your plan changed — update?" bar | `generate_plan` / `accept_plan` in `src/planner/service.py` (preview, accept), `frontend/src/lib/replan.ts`, Schedule page bar | **Automatic replans that tell the user what moved** ([[Scheduling algorithm]] R44, decided 2026-12-10) |
| Chat extras: explanation level toggle (CHT-10), "Why this answer?" panel (CHT-11), voice input (CHT-12) | references in `frontend/src/pages/chat/ChatThread.tsx`, `src/chat/service.py`, `src/orchestrator/` (`pipeline.py`, `handlers.py`, `next_steps.py`), `src/ai/llm.py`, `src/ai/fallback.py`, `src/models/schemas.py` — search for each use case ID | — (decided 2026-12-10) |
| "What should I study now?" (DSH-03) | `next_suggestion` in `src/planner/service.py`, `GET /dashboard/next` in `src/planner/router.py`, its Dashboard card | Today tab + butler suggestions (decided 2026-12-10) |
| Guest account (ACC-11) and read-only demo student (ACC-08) | `POST /auth/guest`, `POST /auth/demo` in `src/auth/router.py`, `src/auth/guest_seed.py`, `src/auth/service.py` (`create_guest`), landing-page buttons | Sign-up required (decided 2026-12-10) |
| Onboarding page | `frontend/src/pages/onboarding/OnboardingPage.tsx` | New users go straight to the Dashboard (decided 2026-12-10) |
| Library page | `src/library/`, `frontend/src/pages/library/` | [[Book]] |
| Existing users' Library files | database + stored files | **dropped**, not migrated |
| Course page **Files tab** | `frontend/src/pages/courses/CourseFilesTab.tsx`, `CourseFilesCard.tsx` | **Books tab** ([[Book]]) |
| Chat lesson mode **inside chat** (lesson / cram / solve sessions, unit quizzes, Lesson tab) | `LessonStateRow`, `LessonAnswerRow` in `src/models/tables.py`; `src/orchestrator/teaching.py` (only the file-lesson, cram and guided-solve parts — the same file also holds the **learner-level chip** and **"answer or learn?"**, which are **kept**, decided 2026-12-10); the calls in `src/orchestrator/pipeline.py`; `frontend/src/pages/chat/LessonTree.tsx`, `parts/UnitQuiz.tsx`, `frontend/src/api/hooks/lesson.ts`, `frontend/src/api/lessonTypes.ts` and their tests | The **[[Lecture]] module** — unit quiz, cram drill and guided solving **move there** (reused, not deleted; decided 2026-12-10) |

> [!warning] Before deleting
> - Search the whole project (backend, frontend, tests, docs, i18n, migrations) for every use, remove cleanly, and follow the team rules rules for schema changes and the logbook.
> - Reusable parts move instead of being deleted: file parsing (`src/library/parsing.py`) → Book code; the rule shapes in `src/progress/rewards.py` → star rules; the unit-quiz idea → [[Lecture]].
> - **Show the user the list before deleting.**

> [!note] Kept
> The Chat **page** is not removed: it is reached by expanding the global butler box ([[Chat module]]).
> Exam disputes, rubrics and cross-references stay; their sources now point to assets/Books instead of Library files ([[Exam module]]).

> [!question] Still open
> - Where the mascot appears on sign-in, landing and onboarding pages, something must replace it visually — this waits for your visual style ([[Q4 Workplace]]).
