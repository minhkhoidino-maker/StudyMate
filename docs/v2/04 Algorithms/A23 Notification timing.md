---
tags: [algorithm, Q2, Q3]
id: A23
status: approved
---
# A23 Notification timing (when to remind)

> [!abstract] In one sentence
> Learn at which hours each user actually opens a reminder, send reminders then, and never spam: one bundled message per hour at most, nothing during rest times.

Added on the answer sheet [[Answer sheet decisions]] (2026-12-10). Method from the team's algorithm research (05–06 Dec): **Thompson sampling**.

## Data in
| Data | From | Why |
|---|---|---|
| Reminders to send (missions, deadlines at risk, review missions, butler suggestions) | [[A05 Scheduling]], [[A08 Weak-point detection]], [[A20 Butler commands]] | what to send |
| For each sent reminder: hour slot, opened or not | notification bell | what the user responds to |
| Rest times, rest days, study window | Schedule settings | when never to send |
| Today's label is still low in the evening | [[A04 Star milestones]] | one gentle reminder *(proposal from the logic review, 2026-12-10 — waiting for the lead's review)* |

## Data out
| Output | Used by |
|---|---|
| Send time for each non-urgent reminder | notification bell (`src/notifications/`) |
| Per-user hour-slot response rates | itself, [[A18 Progress aggregation]] habit profile |

## Runs and storage
| | |
|---|---|
| **Runs when** | the reminder queue is checked every 15 minutes; a notification is opened or ignored |
| **Reads** | pending reminders (A05, A08, A04, A20), NotificationPreferences, rest times |
| **Writes (where the result lives)** | Notification; per-user hour-slot counts (proposal: JSON column on NotificationPreferences) |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
1. **Urgent** messages (a deadline that can no longer be met, R54 in [[Scheduling algorithm]]) are sent **at once** — no timing.
2. **Non-urgent** reminders: each hour slot of the study window has a Beta(opened + 1, ignored + 1) belief. To pick a slot, draw one sample per slot and take the highest (**Thompson sampling**): good slots are used more, others are still tried now and then.
3. **Bundle**: reminders due in the same hour become **one** message.
4. **Never** during rest times, rest days or outside the study window.
5. Update the chosen slot's belief when the reminder is opened (or after `OPEN_WINDOW` without opening).

## Parameters (starting values, fixed by the benchmark)
| Name | Start | Meaning |
|---|---|---|
| slot size | 1 hour | |
| `MAX_PER_HOUR` | 1 bundled message | anti-spam |
| `OPEN_WINDOW` | 3 h | after this, counted as ignored |

## Confidence score
Number of reminders observed for the chosen slot: `n / (n + 10)`.

## AI check
None: the choice is a sampling rule; there is no text for AI to improve.

## Connections
- Fed by: [[A05 Scheduling]], [[A08 Weak-point detection]], [[A20 Butler commands]], schedule settings, [[A04 Star milestones]].
- Feeds: notification bell, [[A18 Progress aggregation]].

## Existing code
`src/notifications/service.py` sends fixed-time reminders today; the "deadline at risk" notice fires only in the last 7 days ([[A05 Scheduling]] step 5 removes that limit for impossible deadlines).

## Benchmark & tests
- Simulated users with a hidden best hour: the share of reminders sent at that hour rises over 2–3 weeks.
- Tests: urgent sent at once; nothing in rest times; two reminders in one hour → one message.

## Limitations
- With few reminders per user it learns slowly; a demo needs simulated data.
- "Opened" is not the same as "studied".

## What the research says
- Thompson sampling: Russo et al. 2018, *A Tutorial on Thompson Sampling* (https://arxiv.org/abs/1707.02038). Duolingo's reminder bandit: Yancey & Settles 2020 (https://research.duolingo.com/papers/yancey.kdd20.pdf).
