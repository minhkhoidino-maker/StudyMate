---
tags: [algorithm, Q2]
id: A06
status: approved
---
# A06 Task understanding and Task–Book link

> [!abstract] In one sentence
> Read a task's description, figure out which Book or asset it is about, what kind of task it is and how much effort it needs; if nothing matches, mark it "unlinked" and try again when new Books or assets appear.

Feature description: [[Task and Book link]].

## Decided by the lead
- The task description may say what to learn or do, based on one Book or asset ([[Task and Book link]]).
- Find: **which Book/asset**, the **type and effort** ([[Task and Book link]]).
- Nothing detected → **"unlinked" mark**; the planner **retries** unlinked tasks against recent Books/assets ([[Task and Book link]]).
- AI can be used for this too ([[Task and Book link]]).

> [!check] Decided (2026-12-10)
> The user can fix a wrong link by hand; a link made by the user is never changed by the algorithm (retry skips it).

## Data in
| Data | From | Why |
|---|---|---|
| Task title, description, Course, type, deadline, est. hours | task form | the thing to understand |
| Books and assets of the same Course (titles, headings, key terms, text) | [[Book]], [[Asset]] | candidates to link |
| Asset relationships | [[A02 Organize and connect]] | a task about asset A probably also needs its prerequisites |
| Asset completion minutes | [[A01 Asset measurement]] | effort of linked work |
| A task typed to the butler | [[A20 Butler commands]] | same input as the task form |

## Data out
| Output | Used by |
|---|---|
| Links task → Book / assets, each with a score | [[A05 Scheduling]], Course page, Book card |
| Type (exam, quiz, lab, assignment, self-study) | [[A05 Scheduling]] (type weight) |
| Effort hours (when the user left it empty) | [[A05 Scheduling]] |
| `unlinked` flag + confidence | [[A05 Scheduling]] retry, [[A17 AI referee]] |

## Runs and storage
| | |
|---|---|
| **Runs when** | a task is created or edited; a Book/asset in the same Course is created or changed; nightly retry of unlinked tasks |
| **Reads** | Task, Book, Asset |
| **Writes (where the result lives)** | link fields on Task (Book/asset ids, type, effort, `unlinked`) |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    T[Task saved] --> N[1 · Normalize text]
    N --> X[2 · Explicit mentions: Book name, asset title, 'chương 3', pages]
    N --> KW[3 · Key terms]
    X --> S[4 · Score every candidate]
    KW --> S
    S --> D{best ≥ LINK_MIN and gap ≥ MARGIN?}
    D -- yes --> L[Link]
    D -- no --> U[Mark unlinked]
    L --> TY[5 · Type + effort]
    U --> TY
    TY --> REF[A17 referee]
    NEW[New Book/asset or nightly replan] -.-> RE[6 · Retry unlinked tasks] -.-> S
```
1. **Normalize**: lower-case, fold Vietnamese diacritics (existing `normalize()`).
2. **Explicit mentions**: exact or fuzzy match of Book names and asset titles; chapter/section numbers ("chương 3", "chapter 2", "bài 5") matched to the Book's headings; page ranges matched to source pages.
3. **Key terms** of the description (same extractor as [[A02 Organize and connect]]).
4. **Score** each Book/asset of the Course: `score = W_EXPLICIT × explicit + W_TEXT × cosine(description, asset text) + W_COURSE × same_course`. Link when the best score ≥ `LINK_MIN` **and** it beats the second best by `MARGIN`; a Book is linked when most of its matching assets agree.
5. **Type and effort**: type from the existing rule words (`quick_add.py` `TYPE_WORDS`, e.g. "thi", "kiểm tra", "đồ án"); effort = hours written in the text (existing `_find_hours`) else the sum of linked assets' `completion_minutes` else the type's default hours.
6. **Retry**: whenever a Book/asset is created or changed in that Course, and at each nightly replan, rescore all unlinked tasks of the Course.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `W_EXPLICIT`, `W_TEXT`, `W_COURSE` | 0.5, 0.35, 0.15 | score weights |
| `LINK_MIN` | 0.45 | minimum score to link |
| `MARGIN` | 0.1 | best must beat second best by this |

## Confidence score
The best score, reduced when the gap to the second best is small: `confidence = best × min(1, gap / MARGIN)`.

## AI check
AI receives the task text and the candidate list (titles + short summaries) and returns its pick (or "none"). The referee keeps AI's pick only when it names a candidate that exists in the Course and the algorithm's confidence is below the level where the benchmark shows the algorithm is usually right ([[A17 AI referee]]). Unlinked tasks are also sent to AI during retries.

## Connections
- Fed by: [[A01 Asset measurement]], [[A02 Organize and connect]], [[A20 Butler commands]].
- Feeds: [[A05 Scheduling]].

## Existing code
`src/planner/quick_add.py` (rule-based parsing of dates, times, type, priority, hours from a task sentence — DSH-05), `src/exams/grading.py` `normalize()`, `src/retrieval/search.py` (keyword + cosine search).

## Benchmark & tests
- Labelled set: 100 real task descriptions with the correct Book/asset.
- Metrics: precision and recall of links, share of correct "unlinked", effort error in hours.
- Tests: a task naming a Book exactly is linked; an empty description stays unlinked; a new matching asset links a previously unlinked task.

## Limitations
- Short descriptions ("làm bài tập") carry little information → often unlinked.
- Different words for the same idea are missed by word overlap.

## What the research says
- For assigning a document to a category, TF-IDF vectors with cosine similarity (nearest neighbour) are a common simple baseline; BM25 is built for ranking and its IDF can hurt classification ([arXiv 1902.03402](https://arxiv.org/pdf/1902.03402), [legal classification baselines](https://arxiv.org/pdf/2401.11852)).
