---
tags: [plan, feature, Q2]
---
# Task and Book link

Source: your answers (2026-12-10). Algorithm: [[A06 Task understanding]].

## Decided
- **Tasks stay** (homework, exams, projects with deadlines under a Course).
- An algorithm navigates the **relationship between tasks and Books**.
- When creating a task, the user writes a **description**; it may say what to learn or what to do, based on one Book or asset.
- The algorithm finds **which Book/asset** the task belongs to and the task's **type and effort**.
- Nothing detected → **"unlinked" mark**; the planner **retries** unlinked tasks against recent Books/assets.
- AI can help ([[AI checking of algorithm results]]).

## How it works (summary of [[A06 Task understanding]])
```mermaid
flowchart LR
    T[Task description] --> M[Explicit mentions: Book name, asset title, 'chương 3']
    T --> K[Key terms]
    M --> S[Score candidates in the Course]
    K --> S
    S --> L{Clear winner?}
    L -- yes --> LINK[Linked: Book / assets]
    L -- no --> UN[Unlinked mark]
    UN -. new Book/asset or nightly replan .-> S
    LINK --> E[Type + effort → planner]
```

## What the link is used for
| Use | Where |
|---|---|
| Plan the Book's work **for** the task (deadline = the earlier one, not counted twice) | [[A05 Scheduling]] |
| Effort hours when the user leaves them empty (from linked assets' completion time) | [[A05 Scheduling]] |
| Show linked tasks on the Book card and linked Books on the task | [[Book]], Schedule page (proposal) |

> [!check] Decided (2026-12-10)
> The user **can fix a wrong link by hand** (pick another Book or unlink), and the algorithm **never changes a link the user made**.
