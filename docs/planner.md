# Planner algorithm (R2). Owner: member 2

The planner is the project's main **deterministic** capability: transparent, testable, and
**the same input always gives the same plan**. No AI, no randomness, no dict/set iteration order,
no `datetime.now()` inside the algorithm (the caller passes `now`).

Code: `src/planner/scheduler.py` (where the sessions go) and `src/planner/work.py` (what is planned,
what moved) hold **pure functions only** (no database, no I/O). The service
(`src/planner/service.py`) loads rows, calls them, saves the result.

The v2 rules (R1–R57) are in `docs/v2/03 Features/Scheduling algorithm.md` and
`docs/v2/04 Algorithms/A05 Scheduling.md`. Part 1 (WP10) is built as described here. Not built yet
(WP11): breaking rules for a deadline, lesson-hour exams, weak-topic reviews, in-between targets,
weekly re-estimates.

## Inputs and output

```python
def plan_work(
    now: datetime,                     # aware, converted to APP_TIMEZONE inside
    items: list[WorkItem],             # open tasks and chosen Books, from work.work_items
    slots: list[FreeSlot],             # weekly + one-off, all kinds
    prefs: StudyPreferences,
    fixed: list[StudySession],         # sessions that must not move
    horizon_days: int = 14,
    first_day: date | None = None,     # no new session before this day
) -> tuple[list[StudySession], dict[str, float]]   # fixed + new sessions, shortfall hours by item key
```

`build_plan` is the same for tasks only; `replan_work` is the automatic replan (below).

Times are local wall-clock (APP_TIMEZONE). All arithmetic is in **whole minutes**.

## Constants (put them at the top of scheduler.py; changing one needs a LOGBOOK entry)

| Name | Value | Meaning |
|---|---|---|
| `GRID_MIN` | 15 | every start/end is on a 15-minute grid |
| `MIN_SESSION_MIN` | 30 | shortest session (SCH-04); shorter free fragments are ignored (SCH-03) |
| `MAX_SESSION_MIN` | 120 | longest session |
| `PRIORITY_WEIGHT` | low 1.0, normal 1.5, high 2.0 | |
| `TYPE_WEIGHT` | exam 1.3, quiz 1.1, lab 1.0, assignment 1.0, self_study 0.8 | |
| `OPTIONAL_FACTOR` | 0.1 | optional tasks (SCH-05) are filled last |
| `SAME_TASK_AFFINITY` | 1.25 | the task studied just before scores higher, so its sessions sit together (R26). The bonus for the same *course* is gone since v2 |
| `MAX_CONTINUOUS_MIN`, `LONG_BREAK_MIN` | 120, 20 | after 120 minutes of study in a row, a break of at least 20 (R13) |
| `HARD_SHORTEN` | 0.3 | material of complexity 1 gets sessions 30 % shorter, never below 30 min (R14) |
| `GUESSED_CONFIDENCE` | 0.5 | how sure the hours of a task are while they are the default of its type (R47) |
| `DEFAULT_HOURS` | assignment 6, lab 4, quiz 3, exam 10, self_study 2 | used when `est_hours` is empty (SCH-02) |
| `AUTO_REST_INTERVALS` | 11:00–13:00, 17:00–19:00 | default daily rest windows skipped by the planner (configurable via `StudyPreferences.daily_rest_intervals`, SET-02) |
| `CLASS_BUFFER_MIN` | 120 | default buffer before & after class times skipped by the planner (configurable via `StudyPreferences.class_buffer_hours`, SET-02) |
| `DEFAULT_FREE_START`, `DEFAULT_FREE_END` | 06:00, 23:59 | weekly free time used until the student saves a free-time grid: every day, the grid's range, where unpainted time counts as free (`with_default_free`, ACC-06) |
| `DEFAULT_STUDY_START`, `DEFAULT_STUDY_END` | 08:00, 22:00 | `preferred_start` / `preferred_end` written into a new account's preferences (signup, guest, demo), so plans don't start at 06:00; the student can change them in Settings (SET-02) |

## Step 1: build the free timeline

For each day `d` from `today` to `today + horizon_days` (inclusive, but not after the latest deadline):

*If the student has never saved a weekly grid (no weekly slot of any kind), the service uses the
default week instead: every day `DEFAULT_FREE_START`–`DEFAULT_FREE_END` free (`planner_slots`). Saving
the grid stores every weekly cell, so the default no longer applies.*

0. A **rest day** (`prefs.rest_weekdays`, `prefs.rest_dates`) has no free time, unless the student pressed
   "Study today" for that date (`prefs.study_dates`) (R6, R7).
1. Start with weekly `free` slots whose `weekday == d.weekday()` plus one-off `free` slots with `on_date == d`.
2. Subtract:
   - every `busy` slot of that day (weekly and one-off), and every `fixed` session;
   - daily rest intervals configured in `prefs.daily_rest_intervals` (defaults to 11:00–13:00, 17:00–19:00);
   - every `class` slot expanded with `prefs.class_buffer_hours` (defaults to 2 hours before and after the class);
   - hours before `prefs.preferred_start` and after `prefs.preferred_end` (SET-02 study window, when configured);
   *(Note: Manual drag & drop in `check_move` still allows users to place sessions in rest/buffer hours if desired).*
3. For today, cut everything before `now` rounded **up** to the grid.
4. Round each remaining interval inward to the grid (start up, end down) and drop intervals
   shorter than `MIN_SESSION_MIN`.
5. Sort intervals by (date, start).

## Step 2: the work (R20–R24)

`work_items(tasks, books, sessions)` makes one item per open task and per Book the student chose:

- **Task**: `est_hours - hours_done`.
- **Book**: the A01 minutes of its unfinished assets (only the chosen assets when the Book itself is not
  chosen), less the minutes of its finished sessions, at least 30. From
  `books.service.schedulable_work` (seam S5), which leaves out Books that are done, late, in the trash,
  in an archived Course, or without an unfinished asset.
- **Task linked to a chosen Book**: one item for the task, with the earlier deadline of the two and the
  larger amount of work, so nothing is counted twice.

The minutes of its planned future sessions that stay come off, rounded up to the grid. Items with
nothing left are skipped. The **subject** of an item is its Course; each Book of the Unsorted Course is
its own subject.

## Step 3: score (SCH-04, shown in SCH-11)

At a candidate session start `s` for task `t`:

```
hours_to_deadline = max((t.deadline - s) in hours, 1)
score(t, s) = PRIORITY_WEIGHT[t.priority] * TYPE_WEIGHT[t.type]
              * (remaining[t] / 60) / hours_to_deadline * 100
if t.optional: score *= OPTIONAL_FACTOR
```

Round to 3 decimals. Higher = more urgent ("deadline closeness × priority × hours left").

## Step 4: greedy fill (earliest slot first)

```
for interval in timeline (chronological):
    cursor = interval.start
    while interval.end - cursor >= MIN_SESSION_MIN:
        candidates = items with work left, a cutoff after the cursor, and room on this day
        if none: break
        pick one (below)
        length = min(wanted length, work left, room in the interval, room today, time to the cutoff)
        # wanted = session_minutes, shorter for complex material (R14); a rest shorter than 30 min
        # is never left over (75 min = 45 + 30)
        if this would make more than MAX_CONTINUOUS_MIN in a row: take a LONG_BREAK_MIN break first
        emit the session; cursor += length + break_minutes, rounded up to the grid
```

**Pick**, in this order:
1. A deadline in danger: if the mandatory work due until some deadline barely fits (slack under one
   session), the earliest deadline of that group goes first (EDF guard, R16).
2. An item of **another subject** than the sessions just before and after, or the same item again. The
   same subject follows itself only when nothing else can go there (R25).
3. Work with a deadline before Books without one (R23).
4. The highest score (× `SAME_TASK_AFFINITY` for the item studied just before); ties: earlier deadline,
   higher priority, tasks before Books, lower id.

**Spare room (R34).** On a normal day sessions fill at most `1 - prefs.spare_share` (80 %) of the daily
maximum, or of the free time if that is less. Only an item that would miss its deadline may use the
rest: the fill runs again with the room open for that item, until no other item is late.

The fill first places only sessions of the full wanted length, then shorter ones in what is left.

`deadline_cutoff(t)`:
- for `type == exam` with `buffer_days_before_exam = b > 0`: midnight starting the day `b` days
  before the deadline day (**buffer day**), **pass 1**;
  The buffer is used only when it fits: if the usable minutes before the buffer day are fewer than the
  exam's remaining minutes, the cutoff is the deadline itself, so an exam due tomorrow is never
  starved by later work (E2E-01);
- otherwise (and in pass 2): the deadline itself.

Run the fill twice: **pass 1** with buffers; then **pass 2** on the timeline left over, without
buffers, only for exam tasks that still have remaining minutes ("buffer day when possible").
Finally, sessions of the same length are swapped within a day while that leaves fewer sessions of one
subject back to back, then more of one task together, never past a deadline or an exam buffer day.

## Step 5: shortfalls (SCH-05)

`shortfalls[t.id] = remaining[t] / 60` (hours, 2 decimals) for every task with remaining > 0 whose deadline is within `horizon_days`.
Never silently drop work: the UI shows each shortfall with the options add free time / lower
hours / mark optional. Books have their own list, `book_shortfalls`.

`confidence` (0–1) = share of the mandatory work that fits × how sure the estimates are (A01's for
Books, `GUESSED_CONFIDENCE` for tasks with default hours) (R47).

## Step 6: reason text (SCH-11)

`reason = f"deadline in {days} days, {priority} priority, {hours_left:.1f} h left"`
is stored in English for logs and the engineering defense. The UI never parses it: it builds the
localized sentence from `session.score` and the task's deadline, priority and hours.

## Invariants: each one is a test in tests/planner/test_scheduler.py

(The v2 rules above have theirs in `tests/planner/test_rules.py`, the automatic replans in
`tests/planner/test_replan.py`.)

1. No two sessions (including fixed ones) overlap.
2. Every session lies inside a free interval, never in class/busy time.
3. Every session ends before its task's deadline.
4. Every session is 30–120 minutes and on the 15-minute grid.
5. Daily planned study ≤ `max_hours_per_day`.
6. Fixed sessions (past, done, partial, missed, locked) are returned unchanged.
7. Sum of planned minutes + shortfall minutes == remaining minutes, per task.
8. Running `build_plan` twice on the same input gives identical output (compare `model_dump()`).
9. An exam gets no session on its buffer day when the work fits without it.
10. Shuffling the order of `tasks` and `slots` in the input does not change the output.

## Replanning (SCH-07, R44, R56; seam S10)

The first plan is made on request (`POST /plans/generate`, or "Study today"). After that every replan is
**automatic**: `service.replan(db, user, reason, start="tomorrow")` runs after the change is saved. There
is no preview. The list of changes that start one is in docs/api.md ("Automatic replans").

**What never moves**: past, done, partial, missed and locked sessions (R41), and sessions the student
placed or dragged (`by_hand`), as long as their work is still open and due later (R36).

**Today stays as it is.** `replan_work` tries, and stops at the first try without a mandatory shortfall:
1. today's missions stay, new sessions from tomorrow;
2. today's missions stay, new sessions may also go in today's free time;
3. today's missions may move too.
A later try is kept only when it leaves less work late. With `start="today"` ("Study today", a day
finished early, an empty day: R7, R37, R38) it begins at 2.

**What moved.** `work.match_sessions` pairs the old and new sessions of the same work, first those at the
same time, then in time order. The same row is kept for both, so ids stay. The differences are stored in
`plan.changes`; a replan that moves nothing leaves the last message as it is.

**Every day** the lazy job `planner.new_day` runs once, on the first visit: what was not marked yesterday
goes back into the plan, and a day without missions takes some from the next days (R38).

**Chat.** "Plan my week" still makes a draft (`accepted=false`) that the student adds with the card's
button, until the butler replaces the cards (WP16).

## Risk color (DSH-02)

`free_hours_before_deadline` = free timeline minutes between now and the deadline (Step 1 with
no sessions placed) / 60. `hours_left = est_hours - hours_done`.
- red: `hours_left > free_hours_before_deadline`
- amber: `hours_left > 0.75 * free_hours_before_deadline`
- green: otherwise
