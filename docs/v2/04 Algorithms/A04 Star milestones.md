---
tags: [algorithm, Q3]
id: A04
status: approved
---
# A04 Star milestones (daily and weekly levels)

> [!abstract] In one sentence
> Decide the star numbers that separate "not focused / normal / good / excellent" days and weeks from real data, instead of guessing them.

## Decided by the lead
- "Calculate average milestone for 'Star'" ([[Algorithms]] item 4).
- Milestones for **daily and weekly** display; the 0–25 / 26–50 / 51–100 / 100+ example "is not accurate, should calculate before deciding" ([[Star]]).
- The labels are only an example: the executing Claude may propose others and asks you ([[Star]]) — answered on the answer sheet, see below.
- A day keeps the **streak** only if it reaches the **daily star milestone** ([[Q3 Progress]]).

> [!check] Decided (2026-12-10)
> The streak is kept by reaching the **first milestone** ("normal").

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> Cut points at the **25 / 60 / 90th percentiles**; labels **Chưa tập trung / Bình thường / Tốt / Xuất sắc**; **floor rule**: "Bình thường" needs at least one real learning action that day.

## Data in
| Data | From | Why |
|---|---|---|
| Star events per day | [[A15 Star rewards]] | the numbers being classified |
| Days the user was active | [[A18 Progress aggregation]] | ignore days the user never opened the app when computing levels (they still count as 0 for the user) |
| Simulated persona days | benchmark data | cold start before there are real users |

## Data out
| Output | Used by |
|---|---|
| Daily thresholds `t1 < t2 < t3` and weekly thresholds `w1 < w2 < w3` | [[A18 Progress aggregation]] (labels, streak) |
| Today's / this week's label | Daily and Weekly progress ([[Q3 Progress]]) |
| This week's label, two weeks in a row | [[A05 Scheduling]] (next week's load) *(proposal from the logic review, 2026-12-10 — waiting for the lead's review)* |
| Today's label still low in the evening | [[A23 Notification timing]] (one gentle reminder) *(proposal from the logic review, 2026-12-10 — waiting for the lead's review)* |

## Runs and storage
| | |
|---|---|
| **Runs when** | nightly (thresholds from the last 28 days); end of each day and each week (labels) |
| **Reads** | StarEvent, active days from A18 |
| **Writes (where the result lives)** | per-user thresholds (proposal: JSON column on StudyPreferences); labels are computed, not stored |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Feedback loop — milestones change what happens next
> [!warning] Proposal from the logic review (2026-12-10), asked for in the team meeting — **waiting for the lead's review**
> Milestones are not only a label: their result goes back into the plan, the reminders and the assets.

```mermaid
flowchart LR
    SE[Star events] --> A04[A04 thresholds + labels]
    A04 --> DAY[Today's label]
    A04 --> WEEK[This week's label]
    DAY -- still low at 20:00 --> A23[A23 one gentle reminder]
    WEEK -- 2 weeks low --> LESS[A05 next week's load x 0.85]
    WEEK -- 2 weeks excellent + plan kept --> MORE[A05 next week's load x 1.10, within caps]
    A18[A18 weekly summary] --> ASSET[Asset status: last studied, needs review]
    ASSET --> REV[A05 review mission + A14 picks more]
```
1. **Day**: if at `NUDGE_HOUR` today's stars are still below `t1` and missions are left, ask [[A23 Notification timing]] for **one** reminder (it picks the minute, never during rest time).
2. **Week**: two weeks in a row "Chưa tập trung" → next week's planned load × `LOAD_DOWN` (a smaller plan the user can keep). Two weeks "Xuất sắc" **and** plan keep rate ≥ `KEEP_MIN` → × `LOAD_UP`, still under the 8 h/day cap. Otherwise no change. The Schedule page says why the load changed.
3. **Assets**: the weekly summary of [[A18 Progress aggregation]] marks assets **needs review** (see there); [[A05 Scheduling]] plans a review mission and [[A14 Question picker]] asks their questions more.

| Name | Start | Meaning |
|---|---|---|
| `NUDGE_HOUR` | 20:00 | when a low day gets its one reminder |
| `LOAD_DOWN`, `LOAD_UP` | 0.85, 1.10 | next week's load after two low / two excellent weeks |
| `KEEP_MIN` | 0.9 | share of missions done as planned needed before raising the load |

## Workflow
```mermaid
flowchart TD
    D[Daily star totals] --> C{Enough real days?}
    C -- no --> SIM[Use simulated persona days]
    C -- yes --> REAL[Use real active days]
    SIM --> Q[Quantiles or natural breaks]
    REAL --> Q
    Q --> SH[Blend global and personal thresholds]
    SH --> SM[Smooth: change at most X % per month]
    SM --> OUT[Thresholds + labels]
```
1. **Collect** daily star totals of active days (all users = global; this user = personal).
2. **Cold start**: until there are `MIN_REAL_DAYS` real days, use simulated days from personas (light, normal, focused, cramming) run through [[A15 Star rewards]].
3. **Cut points**: quantiles of the distribution (proposal: 25th, 60th, 90th percentiles → not focused / normal / good / excellent), or Jenks natural breaks if the data form clear groups; the benchmark picks one.
4. **Personal blend** (Bayesian average): `t_user = (C × t_global + n × t_personal) / (C + n)`, n = the user's active days. New users get global levels; regular users get levels that fit them.
5. **Smooth**: thresholds change at most `MAX_MONTHLY_CHANGE` per recalculation, and a label already earned on a past day is never taken back.
6. **Weekly**: computed the same way on weekly totals (not just 7 × daily, because weeks have rest days).

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| percentiles | 25 / 60 / 90 | cut points |
| `MIN_REAL_DAYS` | 200 user-days | before this, simulated days |
| `C` | 14 | days of personal data needed to trust personal levels half-way |
| `MAX_MONTHLY_CHANGE` | 15 % | stability |
| recalculation | monthly | |

## Confidence score
Grows with the number of real days used: `n / (n + C)` for personal, and the size of the global sample for global thresholds.

## AI check
AI receives the distribution summary and the proposed thresholds and may suggest others; the referee keeps AI's only if its thresholds split the benchmark personas in the right order better (fewer misordered personas) ([[A17 AI referee]]).

## Connections
- Fed by: [[A15 Star rewards]], [[A18 Progress aggregation]].
- Feeds: [[A18 Progress aggregation]] (labels, streak), [[A05 Scheduling]], [[A23 Notification timing]].

## Existing code
None (coins have no levels).

## Benchmark & tests
- Persona simulation: each persona's typical day must land in the expected label.
- Tests: thresholds strictly increasing; past labels never change; a new user gets global thresholds.

## Limitations
- Quantile levels are relative: if everyone studies little, "good" means little. A minimum absolute floor (e.g. "normal" needs at least one real learning action) avoids that.

## What the research says
- **Quantile** classes hold equal numbers of items; **natural breaks (Jenks)** place breaks where data cluster (like 1-D k-means) and are weak for low-variance data ([Esri: data classification methods](https://pro.arcgis.com/en/pro-app/3.5/help/mapping/layer-properties/data-classification-methods.htm), [Wikipedia: Jenks](https://en.wikipedia.org/wiki/Jenks_natural_breaks_optimization)).
- The **Bayesian average** `(C·m + n·R)/(C+n)` blends a prior with a user's own data, trusting the user's data more as n grows ([Wikipedia: Bayesian average](https://en.wikipedia.com/wiki/Bayesian_average), [Evan Miller](https://evanmiller.org/bayesian-average-ratings.html)).
