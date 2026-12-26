---
tags: [algorithm, Q2]
id: A05
status: approved
---
# A05 Scheduling (extends the existing planner)

> [!abstract] In one sentence
> Keep today's deterministic planner and teach it new things: plan Books as well as tasks, mix subjects instead of grouping them, keep spare room as a reserve, break rules only when a deadline is in danger, and replan after a week from strengths and weaknesses.

Feature description: [[Scheduling algorithm]]. This note is the algorithm design. **Every rule in one table: [[Scheduling algorithm#All schedule rules (one table)]].**

## Decided by the lead
- **Extend** `src/planner/scheduler.py`, don't rewrite ([[Scheduling algorithm]]).
- Rules: no studying non-stop; **no same subject back to back**; must have breaks; long-term plan → clear deadlines; … more rules ([[Scheduling algorithm]]).
- **Rule breaking is for deadlines that are too near**: judge whether each deadline can be met with all rules kept; if not, break rules **least harmful first**, within **limits**, **change the plan and tell the user**; if still impossible, **warn as soon as detected**. The **coefficient (hệ số)** is a **deadline-risk measure**; **spare room** is a **reserve** used first. "Follow the user's intent" is **open** ([[Scheduling algorithm#Breaking rules when a deadline is too near]]).
- Schedule by the **measuring scale** (difficulty, complexity, completion time, length) → plan immediately → **after 1 week, reschedule** from strengths/weaknesses.
- **Books are scheduled; a Book with no asset is not** ([[Scheduling algorithm]]).
- Finished today's work → **more work is added automatically** ([[Scheduling algorithm]]).
- Weak topics → **schedule a review session** ([[Exam module]]).
- Tasks stay; tasks and Books are linked ([[Task and Book link]]).

## Data in
| Data | From | Why |
|---|---|---|
| Tasks: deadline, type, priority, est. hours, done hours | Tasks (existing) | what must be done |
| Task ↔ Book/asset links, task effort | [[A06 Task understanding]] | est. hours when the user leaves it empty; Book work counted once |
| Books: deadline, assets, done/late | [[Book]] | Book study work |
| Asset completion minutes, difficulty, complexity | [[A01 Asset measurement]] via [[A10 Rating blend]] | how long a Book takes; session length |
| Free time grid, classes, busy slots, preferences | existing planner inputs | when the user can study |
| Session history: done / partial / missed / moved by hand | existing `StudySession` rows | remaining work; fixed sessions |
| Weak topics | [[A08 Weak-point detection]] | review sessions |
| Personal time calibration | [[A01 Asset measurement]] | after one week, better estimates |
| Habit profile (usual hours, session length, plan keep rate) | [[A18 Progress aggregation]] | personalize the plan |
| Asset status: last studied, needs-review flag | [[A18 Progress aggregation]] | plan a review mission *(proposal from the logic review, 2026-12-10 — waiting for the lead's review)* |
| This week's label, two weeks in a row | [[A04 Star milestones]] | change next week's load *(proposal from the logic review, 2026-12-10 — waiting for the lead's review)* |
| Commands from the butler (add, move, replan) | [[A20 Butler commands]] | same input as the page's own buttons |

## Data out
| Output | Used by |
|---|---|
| Study sessions (task or Book/asset, start, end, score, reason) | Schedule page, [[A18 Progress aggregation]] (done/left), [[A15 Star rewards]] |
| Shortfalls (work that does not fit) | Schedule page (existing SCH-05 options) |
| Deadline-risk coefficient per deadline, rules broken (which, where, why) | Schedule page warning ("do it + tell"), notifications |
| Missions done / partial / missed + planned length | [[A22 Study time counting]] (time when no timer ran) |
| Reminders: next mission, deadlines at risk | [[A23 Notification timing]] |
| Today's plan, deadline risk | [[A20 Butler commands]] (answers "what should I do now?") |

## Runs and storage
| | |
|---|---|
| **Runs when** | every plan generation / replan; a task or Book is added or changed; a session is marked missed; the daily replan |
| **Reads** | Task, FreeSlot, StudyPreferences, Course, Book, Asset measurements, TopicMastery, StudySession (done/missed), habit profile |
| **Writes (where the result lives)** | StudyPlan, StudySession (with deadline risk and rules broken) |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    IN[Tasks + Books + free time + history] --> W[1 · Build work items]
    W --> K[2 · Spare-room reserve]
    K --> TL[3 · Free timeline — existing Step 1]
    TL --> SC[4 · Score — existing formula + difficulty]
    SC --> G[5 · Greedy fill with new rules]
    G --> RV[6 · Insert review sessions for weak topics]
    RV --> SF[7 · Shortfalls]
    SF --> DC[7b · Deadline check → break rules if needed]
    DC --> REF[A17 referee] --> OUT[Plan]
    OUT -. day done early .-> PF[8 · Pull next sessions forward]
    OUT -. every week .-> WK[9 · Weekly re-estimate + replan]
```
1. **Work items**: every open task (as today) **plus** every Book/asset **the user chose to schedule** (and every lecture whose schedule switch is on) that has ≥ 1 unfinished asset. A chosen Book without a deadline is planned after all work with a deadline. A Book's remaining minutes = sum of `completion_minutes` of its unfinished assets. If a task is linked to a Book ([[A06 Task understanding]]), the Book's work is planned *for* that task (deadline = the earlier of the two) so it is not counted twice.
2. **Spare room (sơ cua)**: a normal plan fills at most `1 − RESERVE_SHARE` of each day's free capacity; the rest is a **reserve** that only the deadline check (step 7b) may use.
3. **Free timeline**: unchanged existing Step 1 (rest windows, class buffer, study window, 15-min grid).
4. **Score**: existing `priority × type × hours left / hours to deadline`, plus for Books a priority from the Book deadline; tasks without est. hours use [[A06 Task understanding]] effort instead of `DEFAULT_HOURS`.
5. **Greedy fill** (existing earliest-slot-first with the EDF safety guard), with new rules:
   - **No same subject back to back**: a candidate of the same Course as the previous session that day gets score × `SAME_SUBJECT_PENALTY`; it is only chosen if nothing else is eligible (so deadlines are never missed because of this rule).
   - **No studying non-stop**: after `MAX_CONTINUOUS_MIN` of study in a row, a break of at least `LONG_BREAK_MIN`.
   - **Breaks**: the existing `break_minutes` between sessions stays.
   - **Hard material, shorter sessions**: session length × `(1 − HARD_SHORTEN × complexity)`, never below 30 min.
   - **Long-term plan → clear deadlines**: a Book or big task with a far deadline gets **intermediate targets** (each asset gets a target date spread evenly before the deadline), shown in the plan.
6. **Reviews**: for each weak topic from [[A08 Weak-point detection]], add a review session (`REVIEW_MIN` minutes) before the next exam of that Course, or within `REVIEW_WITHIN_DAYS`.
7. **Shortfalls**: unchanged existing Step 5.
7b. **Deadline check and rule breaking**: see the section below.
8. **Day done early → add more automatically**: when all of today's sessions are done, replan from `now` and pull the next sessions forward into today's remaining free time (up to `max_hours_per_day`).
9. **Weekly re-estimate**: once a week, update estimates with personal calibration ([[A01 Asset measurement]]) and strengths/weaknesses ([[A08 Weak-point detection]]): strong topics get `× STRONG_FACTOR` time, weak ones `× WEAK_FACTOR`; then replan.

**Follow the user's intent** (R36, Claude's proposal accepted on the answer sheet, waiting for the lead's review): the user can refuse one broken rule and the planner tries the next level; hand-dragged sessions stay where the user put them. *(My earlier idea — relax a rule after the user moves sessions the same way 3 times — is withdrawn; it was based on a wrong reading of the draft.)*

## Deadline check and rule breaking
**Decided by the lead (2026-12-10)**: breaking rules is for deadlines that are too near. An algorithm judges whether a deadline has enough time **with all rules kept**; if not, it **breaks rules so the user makes the deadline**. Breakable: same subject back to back, rest times + class buffer, max hours per day + breaks (+ non-stop limit), rest days + spare room. **Least harmful first.** **Limits** proposed by Claude. **Do it + tell.** If still impossible: **warning as soon as detected**. The coefficient is a **deadline-risk measure**. Rules R48–R55: [[Scheduling algorithm#10. Breaking rules to make a deadline]].

```mermaid
flowchart TD
    P[Plan with all rules] --> R[Risk coefficient per deadline]
    R --> Q{Any coefficient above 1?}
    Q -- no --> DONE[Keep plan]
    Q -- yes --> L[Open the next relaxation level for that task only]
    L --> RE[Replan that task's work with the level open]
    RE --> Q2{Coefficient at most 1 now?}
    Q2 -- no, levels left --> L
    Q2 -- yes --> TELL[Save plan + tell: which rules, which days, why]
    Q2 -- no, none left --> WARN[Warning now + shortfall options]
```

**1 · Risk coefficient (hệ số)** for each open task / Book with a deadline:
`risk = remaining minutes ÷ usable minutes before the deadline` (usable = free time under the rules currently allowed, respecting daily caps — the existing `_usable_minutes_until` computes this).
- `risk ≤ 1 − RESERVE_SHARE` → safe; the reserve stays untouched.
- `1 − RESERVE_SHARE < risk ≤ 1` → tight: allowed to use the spare-room reserve.
- `risk > 1` → cannot be met with the rules kept → break rules.

**2 · Relaxation levels, least harmful first** (order decided on the answer sheet, 2026-12-10):
| Level | Opens | Why this order |
|---|---|---|
| 0 | spare-room reserve | it exists for exactly this |
| 1 | exam buffer day (already done by today's two-pass fill) | already in the code |
| 2 | same subject back to back | costs learning quality a little, no extra effort |
| 3 | class buffer (2 h around classes) | small loss of comfort |
| 4 | rest times (11–13, 17–19) | meal/rest time, used less willingly |
| 5 | shorter breaks and longer non-stop study (down to the cap) | more fatigue |
| 6 | more hours per day (up to the cap) | much more effort |
| 7 | rest days | the user chose not to study then |

Each level is opened **only for the task in danger and only on the days before its deadline**, never for the whole plan. After each level, recompute the risk; stop at the first level that brings `risk ≤ 1`.

**3 · Limits (caps)** — decided on the answer sheet, hard even when breaking: max hours per day ≤ `MAX_DAY_CAP` (8 h); breaks ≥ `MIN_BREAK_CAP` (5 min); non-stop ≤ `MAX_NONSTOP_CAP` (150 min); never in class/busy time, never past the deadline, never moving fixed sessions.

**4 · Tell the user** (do it + tell): a warning on the Schedule page and Today tab, e.g. *"To finish OOP Lab 3 by Friday, I used your Sunday rest day and 1 h of Thursday's lunch break."* Stored: task, levels used, days affected.

**5 · Still impossible** (all levels open, risk still > 1): **warning as soon as detected** — today's "deadline at risk" notification only fires within the last 7 days before a deadline (`src/notifications/service.py`), so that limit must go for this case; plus the existing shortfall options (add free time, lower hours, mark optional).

**6 · When it runs**: at every plan generation/replan, when a task or Book is added or changed, when sessions are marked missed, and at the daily replan.

Confidence: high when estimates are confident ([[A01 Asset measurement]]); a risk near 1 with low-confidence estimates is flagged. AI check ([[A17 AI referee]]): AI may propose another set of broken rules; kept only if it reaches risk ≤ 1 at a lower level (less harm) and passes all caps and invariants.

Tests: deadline that fits → no rule broken, reserve kept; tight deadline → only the reserve used; impossible without rest day → rest day used only before that deadline and only for that task; caps never exceeded; still impossible → warning on the same run, however far the deadline is; the user is told the exact rules and days.

## Priority changes and the user's order
**Decided by the lead (2026-12-10)**: a priority change during the day, or new information from a newly added asset/Book, → **automatic replan from tomorrow onward** (today's missions unchanged). The **order in which the user really does tasks** feeds the prioritizing: **adjust the plan's order** and **suggest priority changes**. Feature: [[Scheduling algorithm#Priority changes and learning the user's order]].

### A · Automatic replan from tomorrow
1. **Triggers**: a task's priority is changed; a new asset is added to a Book (its measured time changes the Book's remaining work, [[A01 Asset measurement]]); a new Book with a deadline is created; an existing asset is re-measured after an edit.
2. **Run**: `build_plan` with `now` = start of tomorrow and today's sessions treated as **fixed** (the existing "fixed sessions never move" rule), so only tomorrow and later change.
3. **Exception (decided)**: today's missions **may change only if a deadline is in danger** (the deadline check finds risk > 1 that cannot be solved from tomorrow); the user is told.
4. **Tell**: a short message lists what moved ("Math moved from Wed to Thu").
5. *Conflict*: today a task edit only shows the "Your plan changed — update?" bar (`frontend/src/lib/replan.ts`); for these triggers it becomes automatic.

### B · Learning the user's order
1. **Record observations**: whenever the user does a mission **out of the planned order** — starts the focus timer on, or marks done, a later mission before an earlier one — store a pair *"chose X over Y"* with features: Course, task type, Book vs task, priority, time of day, hours to deadline.
2. **Learn preferences**: a simple pairwise model (Bradley–Terry / logistic regression on feature differences) gives each feature a preference weight for this user, e.g. "labs before reading", "this Course first in the morning".
3. **Adjust the order quietly**: the planner's score gets a bounded multiplier `pref ∈ [PREF_MIN, PREF_MAX]` from the model. It never overrides the deadline safety guard, never breaks a hard rule, and is ignored when the deadline-risk coefficient of another task is above 1.
4. **Suggest priority changes**: when one task/Course is chosen first in at least `SUGGEST_SHARE` of the last `SUGGEST_WINDOW` chances while its priority is lower than the ones it beats, show a card: "You usually do OOP first — make it high priority?". Accepting changes the priority (→ part A); refusing silences that suggestion for `SUGGEST_COOLDOWN`.

| Parameter | Start (proposal) | Meaning |
|---|---|---|
| `PREF_MIN`, `PREF_MAX` | 0.85, 1.2 | how much the learned order may move scores |
| `MIN_PAIRS` | 10 | observations before the model is used |
| `SUGGEST_SHARE`, `SUGGEST_WINDOW` | 0.7, 10 | when to suggest a priority change |
| `SUGGEST_COOLDOWN` | 14 days | after a refused suggestion |

Confidence: grows with the number of observations (`n / (n + MIN_PAIRS)`). AI check ([[A17 AI referee]]): AI may read the observations and propose a suggestion text or a different reading of the habit; kept only if it matches the recorded data.

Tests: priority change at 15:00 → today's missions unchanged, tomorrow reordered; new asset adds work → Book sessions added from tomorrow; learned "labs first" reorders two same-deadline tasks but never makes a deadline fail; suggestion appears after 7 of 10, not after 6; refused suggestion stays silent for 14 days.

## Tasks on lesson hours
**Decided by the lead (2026-12-10)**: a list of task types can be placed on a lesson hour (class slot) — for now only **Exam**; placement is **automatic, the user can change it**; the exam is drawn **on top of the class block**; the lesson hour gets a **task type icon**; study sessions **are still planned before the exam** (deadline = class start, buffer day kept). Feature: [[Scheduling algorithm#Tasks on lesson hours]].

Proposed algorithm:
1. **Allowed types**: a constant list `LESSON_HOUR_TYPES = [exam]` (more can be added later).
2. **Match**: for a task of an allowed type, look for a *class* slot of the **same Course** on the deadline's date (weekly slot with that weekday, or a one-off slot with that date) whose time range contains the deadline time. If the deadline has no time (end of day, 23:59 — the existing default in `quick_add.py`), take that day's first class of the Course.
3. **Place**: store the link `task → slot + date`. If no class matches, the task is not placed (shown as a normal deadline).
4. **User change**: the user can move the exam to another lesson hour of the same Course, or remove it from lesson hours; a user's choice is never overwritten by step 2.
5. **Planner**: class time stays blocked for study sessions (as today). The exam's deadline for planning = **start of the lesson hour**; the existing exam buffer day and two-pass fill stay unchanged.
6. **Display data**: each lesson hour carries the icons of the task types placed on it; the calendar draws the task over the class block; the Today tab lists exams on today's lesson hours.
7. **Re-match** when the task's deadline or Course changes, or the class slots are edited (unless the user placed it by hand).

Data in: tasks (type, Course, deadline), class slots (Course, weekday/date, start, end). Data out: task ↔ lesson-hour links, icons per lesson hour. Confidence: 1 for an exact time match, lower for the "first class of the day" fallback. AI check: none needed for an exact match; the fallback may be checked by [[A17 AI referee]] (AI must name a real class slot of that Course).

Existing code: class slots already have a `course_id` and `label` (`FreeSlotRow`, v1.16); tasks have `course_id`, `type`, `deadline`.

Tests: exam inside a class → placed; exam at 23:59 with one class that day → placed on it; no class that day → not placed; user move kept after a re-match; prep sessions end before the class starts.

## Rest days and empty days
**Decided by the lead (2026-12-10)**: rest days set **weekly** and by **specific dates**; no missions on rest days; a **"Study today"** button on a rest day pulls missions from the next days and replans the other days; an **empty day** (no missions, not a rest day) **automatically** takes missions from the next days; a deadline on a rest day → plan to **finish before it**, and if the work is still not done the deadline **stays with a warning**. Feature: [[Scheduling algorithm#Empty day and rest days]].

Proposed algorithm:
1. **Store** rest days in the study preferences: `rest_weekdays` (e.g. Sunday) and `rest_dates` (list of dates). A rest day can be undone for one date by the "Study today" choice (stored as an exception for that date).
2. **Timeline** (existing Step 1): a rest day contributes **no free time**, unless the user pressed "Study today" for that date.
3. **Deadline on a rest day**: the task's planning cutoff becomes the **end of the last non-rest day before it**; the real deadline is unchanged. If after planning the task still has a shortfall, or on the rest day the task is not done, show a **warning** ("deadline on a rest day, X h still left"); the deadline is kept.
4. **Study today** (rest day) and **empty day** use the same step: replan from *now* with today's free time open, so the greedy fill pulls the earliest upcoming missions into today; the following days are replanned by the same run. For the empty day this runs automatically when the Today tab opens (and at the daily replan); for a rest day only on the button.
5. Exams on lesson hours are not affected: a class on a rest day still shows its exam.

Conflict to keep in mind: the existing free-time grid can already mark a whole day *busy*; rest days are a separate, simpler setting so the user does not have to repaint the grid.

Tests: no mission on a rest day; "Study today" fills today and shifts later missions; deadline on Sunday with Sunday as rest day → all sessions end by Saturday; leftover work → warning, deadline unchanged; empty Tuesday pulls Wednesday's missions.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `RESERVE_SHARE` | 0.2 | share of free time kept as spare room |
| `MAX_DAY_CAP`, `MIN_BREAK_CAP`, `MAX_NONSTOP_CAP` | 8 h, 5 min, 150 min | limits while breaking rules for a deadline |
| `SAME_SUBJECT_PENALTY` | 0.3 | score multiplier for same Course back to back |
| `MAX_CONTINUOUS_MIN`, `LONG_BREAK_MIN` | 120, 20 | non-stop limit |
| `HARD_SHORTEN` | 0.3 | complexity 1 → sessions 30 % shorter |
| `REVIEW_MIN`, `REVIEW_WITHIN_DAYS` | 30, 3 | review sessions |
| `STRONG_FACTOR`, `WEAK_FACTOR` | 0.8, 1.25 | weekly re-estimate |
| existing constants | unchanged | `GRID_MIN 15`, `MIN_SESSION_MIN 30`, `MAX_SESSION_MIN 120`, `HORIZON_DAYS 14`, rest 11–13 & 17–19, class buffer 120 min |

## Confidence score
- Feasibility: `planned minutes / remaining minutes` (1 = everything fits).
- Estimate quality: average confidence of the asset/task estimates used.
- `confidence = feasibility × estimate_quality`.

## AI check
AI receives the inputs and the plan (as a compact table) and may suggest moves. The referee keeps AI's plan only if it passes **all** planner invariants (no overlaps, inside free time, before deadlines, 30–120 min, daily cap, fixed sessions untouched — the existing tests) **and** improves the plan score (less shortfall, fewer same-subject pairs, more spare room) ([[A17 AI referee]]).

## Connections
- Fed by: [[A01 Asset measurement]], [[A10 Rating blend]], [[A06 Task understanding]], [[A08 Weak-point detection]], [[A18 Progress aggregation]], [[A04 Star milestones]], [[A20 Butler commands]].
- Feeds: [[A18 Progress aggregation]], [[A15 Star rewards]], Schedule page, [[A20 Butler commands]], [[A22 Study time counting]], [[A23 Notification timing]].

> [!warning] Conflicts with today's code (must be resolved in the code)
> - Today's planner **groups** sessions of the same course together (`SAME_TASK_AFFINITY`, `SAME_COURSE_AFFINITY`, and a final reorder "so sessions of the same course/task sit next to each other" — `docs/planner.md` Step 4). **Decided**: remove `SAME_COURSE_AFFINITY` and the same-course regroup; **keep `SAME_TASK_AFFINITY`** (two sessions of the same task may sit together).
> - Today a replan is a **preview** the user must accept (SCH-07). **Decided**: **all replans are automatic** and tell the user what moved; the preview/accept flow and the "Your plan changed — update?" bar are removed.
> - Changing a planner constant needs a LOGBOOK entry (`docs/planner.md`).

> [!check] Decided (2026-12-10)
> - Only Books/assets **the user chose** are scheduled (asked at creation, changeable on the Book/asset page; one asset can be scheduled alone). **Lectures are scheduled automatically**, with a switch to stop any time.
> - A chosen Book **without a deadline** fills free time **after** all work with a deadline (like optional tasks, low weight).

## Existing code
`src/planner/scheduler.py` (pure functions), `src/planner/service.py`, spec `docs/planner.md` with 10 invariants tested in `tests/planner/test_scheduler.py`; `src/planner/quick_add.py` parses task sentences.

## Benchmark & tests
- Keep all 10 existing invariants; add: no two same-Course sessions back to back when another candidate exists; spare room ≥ `RESERVE_SHARE` when no deadline is in danger; rules broken only for a task at risk, only before its deadline, never past the caps; Books with no asset never appear; review sessions appear for weak topics; pull-forward never exceeds the daily cap.
- Simulation: 4 weeks of a simulated student who skips 30 % of sessions — deadlines should still be met by breaking the mildest rules first, and impossible deadlines warned about on the first day they become impossible.

## Limitations
- A greedy planner is fast and explainable but not optimal.
- Estimates are only as good as [[A01 Asset measurement]]; the weekly re-estimate corrects them slowly.

## What the research says
- **Interleaving** (mixing subjects/problem types) beat blocked practice in a 54-class randomized trial: 61 % vs 38 % on a delayed test (d = 0.83); Rohrer & Hartwig still suggest some blocked practice when a skill is brand new ([IES WWC study](https://ies.ed.gov/ncee/WWC/Study/80702), [Rohrer & Hartwig PDF](https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-spaced-and-interleaved-mathematics-practice-rohrer-hartwig.pdf)). This supports your "no same subject back to back" rule.
- **Short breaks** (≤ 10 min) reduce fatigue and raise vigor (small effects, d ≈ 0.35); performance gains appear for less demanding tasks and longer breaks help more ([meta-analysis, PLOS ONE 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9432722/)).
