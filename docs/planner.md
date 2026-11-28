# Planner algorithm (R2). Owner: member 2

The planner is the project's main **deterministic** capability: transparent, testable, and
**the same input always gives the same plan**. No AI, no randomness, no dict/set iteration order,
no `datetime.now()` inside the algorithm (the caller passes `now`).

Code: `src/planner/scheduler.py` holds **pure functions only** (no database, no I/O). The service
(`src/planner/service.py`) loads rows, calls the scheduler, saves the result.

## Inputs and output

```python
def build_plan(
    now: datetime,                     # aware, converted to APP_TIMEZONE inside
    tasks: list[Task],                 # status != done
    slots: list[FreeSlot],             # weekly + one-off, all kinds
    prefs: StudyPreferences,
    fixed: list[StudySession],         # sessions that must not move: past, done/partial/missed, locked
    horizon_days: int = 14,
) -> PlanDraft                         # sessions: list[StudySession-like], shortfalls: dict[int, float]
```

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

## Step 2: remaining work

`remaining[t] = est_hours(t) * 60 - hours_done(t) * 60 - minutes of fixed planned/locked future sessions of t`
(rounded up to the grid, min 0). Tasks with `remaining == 0` are skipped.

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
day_used[d] = minutes of fixed sessions on d that count as study
for interval in timeline (chronological):
    cursor = interval.start
    while interval.end - cursor >= MIN_SESSION_MIN:
        cap_today = prefs.max_hours_per_day*60 - day_used[d]
        if cap_today < MIN_SESSION_MIN: break
        candidates = tasks with remaining > 0 whose deadline_cutoff >= cursor + MIN_SESSION_MIN
        if none: break
        # EDF feasibility guard: if any mandatory task has slack < min(session_minutes, MAX_SESSION_MIN)
        # against usable capacity (respecting daily caps and breaks) before its hard deadline,
        # pick the earliest-deadline eligible mandatory task in that urgent group;
        # otherwise pick the candidate with the highest score(t, cursor)
        # (with SAME_TASK_AFFINITY / SAME_COURSE_AFFINITY when continuing the previous session on that day);
        # ties: earlier deadline, then higher priority, then lower task id
        length = min(prefs.session_minutes, MAX_SESSION_MIN, remaining[t],
                     interval.end - cursor, cap_today, deadline_cutoff(t) - cursor)
        length = floor to grid
        if length < MIN_SESSION_MIN: mark t ineligible for this interval; continue
        emit session(t, cursor, cursor + length, score, reason)
        remaining[t] -= length; day_used[d] += length
        cursor += length + prefs.break_minutes, rounded up to grid
```

`deadline_cutoff(t)`:
- for `type == exam` with `buffer_days_before_exam = b > 0`: midnight starting the day `b` days
  before the deadline day (**buffer day**), **pass 1**;
  The buffer is used only when it fits: if the usable minutes before the buffer day are fewer than the
  exam's remaining minutes, the cutoff is the deadline itself, so an exam due tomorrow is never
  starved by later work (E2E-01);
- otherwise (and in pass 2): the deadline itself.

Run the fill twice: **pass 1** with buffers; then **pass 2** on the timeline left over, without
buffers, only for exam tasks that still have remaining minutes ("buffer day when possible").
Finally, safely reorder same-duration new sessions within each day so sessions of the same course/task sit next to each other without violating deadlines or exam buffer days.

## Step 5: shortfalls (SCH-05)

`shortfalls[t.id] = remaining[t] / 60` (hours, 2 decimals) for every task with remaining > 0 whose deadline is within `horizon_days`.
Never silently drop work: the UI shows each shortfall with the options add free time / lower
hours / mark optional.

## Step 6: reason text (SCH-11)

`reason = f"deadline in {days} days, {priority} priority, {hours_left:.1f} h left"`
is stored in English for logs and the engineering defense. The UI never parses it: it builds the
localized sentence from `session.score` and the task's deadline, priority and hours.

## Invariants: each one is a test in tests/planner/test_scheduler.py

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

## Replanning (SCH-07)

Replan = `build_plan(now, ...)` with `fixed` = all past sessions + all locked sessions + all
sessions with status != planned. The new plan is a **preview** (`accepted=false`, `version+1`);
the UI shows a before/after diff (sessions added / moved / removed, keyed by task_id + date +
start). Accept replaces only future, unlocked, planned sessions.

## Risk color (DSH-02)

`free_hours_before_deadline` = free timeline minutes between now and the deadline (Step 1 with
no sessions placed) / 60. `hours_left = est_hours - hours_done`.
- red: `hours_left > free_hours_before_deadline`
- amber: `hours_left > 0.75 * free_hours_before_deadline`
- green: otherwise
