---
tags: [algorithm, Q2]
id: A12
status: approved
---
# A12 Lecture pattern (organizing a Book into a lecture)

> [!abstract] In one sentence
> Work out a good learning order for a Book's assets (what must come first), find the gaps, reuse what the user already wrote, and let AI fill only the gaps — producing a connected path of assets on the whiteboard that is the lecture.

Feature description: [[Lecture]].

## Decided by the lead
- The lecture algorithm must be **clever**; a lecture creates a **pattern that organizes the Book** ([[Lecture]]).
- It can **create new assets** or **refine the user's assets**, then **connect them with arrows** into one complete lecture ([[Lecture]]).
- If the user says not to touch an asset → **copy** and refine the copy ([[Lecture]]).
- **Use the information that already exists** ([[Lecture]]).
- Started by a button on the Book or from chat ([[Lecture]]).
- When the user doesn't understand a spot: **highlight in the content + explanation in the AI column** ([[Lecture]]).

## Data in
| Data | From | Why |
|---|---|---|
| Book assets, key terms, definitions | [[Asset]], [[A02 Organize and connect]] | material and relationships |
| Prerequisite arrows, clusters | [[A02 Organize and connect]] | order and sections |
| Difficulty, completion minutes | [[A01 Asset measurement]] | easy → hard, lecture length |
| Weak topics | [[A08 Weak-point detection]] | spend more on weak parts |
| "Don't touch" flags on assets | the user | copy instead of edit |
| Questions the user asks during the lecture | chat / lecture view | highlights and explanations |
| Source order and heading tree of a converted file | [[A13 File to Book conversion]] | default lecture order |
| "Make a lecture of this Book" from the butler | [[A20 Butler commands]] | same input as the lecture button |

## Data out
| Output | Used by |
|---|---|
| Ordered lecture path: list of assets (existing, copied, new) + arrows | whiteboard |
| Gap list (concepts used but never explained) | AI (writes only these), the user |
| Highlights + AI-column notes | [[Asset]] |
| New and copied assets of the lecture | [[A01 Asset measurement]] (measured like any asset), [[A07 Question generation]] (practice on the lecture) |

## Runs and storage
| | |
|---|---|
| **Runs when** | the user (or the butler) asks for a lecture of a Book; the user edits the lecture path |
| **Reads** | Asset, AssetLink, TopicMastery, Asset measurements |
| **Writes (where the result lives)** | copied and gap-filling Assets (`created_by`), AssetLink of kind lecture, highlights on Asset |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    S[Create lecture] --> G[1 · Concept graph from assets]
    G --> P[2 · Prerequisite order: topological sort]
    P --> SEC[3 · Sections from clusters]
    SEC --> GAP[4 · Find gaps]
    GAP --> RE[5 · Reuse existing assets first]
    RE --> AI[6 · AI writes only the gaps / refines — copies when protected]
    AI --> CON[7 · Connect with arrows, place on whiteboard]
    CON --> ASK[8 · During study: highlight + explain in AI column]
```
1. **Concept graph**: nodes = key concepts and assets; edge A → B when B uses a concept defined in A ([[A02 Organize and connect]]).
2. **Order**: topological sort of the prerequisite graph; when several orders are valid, break ties by lower difficulty first, then weak topics earlier, then the original file order. Cycles are broken at the weakest arrow.
3. **Sections**: clusters become lecture sections, each starting with its most "basic" asset.
4. **Gaps**: concepts that are used but never defined in the Book; sections with no practice (no quiz/flash card) get a "needs practice" gap.
5. **Reuse first**: every gap is first matched against existing assets (also in other Books of the same Course).
6. **AI** writes new assets only for the remaining gaps and may refine assets — on a **copy** when the asset is protected. New assets are marked as AI-written.
7. **Connect** the path with arrows (label "next"), place it with the layered layout of [[A02 Organize and connect]].
8. **Asking**: when the user selects a spot and asks, the spot is highlighted and AI's explanation goes in the asset's AI column.

## Units, lessons, unit quiz, cram drill, guided solving
**Decided by the lead (2026-12-10)**: Lecture is its own module, shaped **Lecture → units → lessons**, with **unit quiz**, **cram drill** and **guided solving**, all **working with the other features and algorithms** ([[Lecture]]).

Proposed algorithm:
1. **Units** = the sections of step 3 (clusters in prerequisite order). A unit larger than `MAX_UNIT_MIN` is split at its weakest internal arrow.
2. **Lessons** = consecutive assets of a unit grouped until their measured time reaches `LESSON_MIN`–`LESSON_MAX` minutes ([[A01 Asset measurement]]); one lesson = one scheduled mission ([[A05 Scheduling]]).
3. **Unit quiz**: `UNIT_QUIZ_N` questions from the unit's assets ([[A07 Question generation]]), more from weak topics ([[A08 Weak-point detection]]); graded by [[A16 Answer grading]]; stars by [[A15 Star rewards]]. **Decided**: a lesson is finished when the user marks it done; a unit when all its lessons are done — the quiz does not block it. Proposal: a low quiz score (< `UNIT_PASS`) suggests the unit's weak assets again.
4. **Cram drill**: for the Course's next exam, a fast session that picks questions like [[A14 Question picker]] but weighted to topics of that exam and to weak topics; [[A05 Scheduling]] can place cram missions in the days before the exam.
5. **Guided solving**: on a problem (a quiz item or a question from the asset), hints come in steps — hint → partial step → full solution. The algorithm decides *when* to give the next step (after a wrong answer or a "help" press) and records how many steps were needed (fewer steps = stronger mastery for [[A08 Weak-point detection]]); AI writes the hint text, checked by [[A17 AI referee]] so it does not give the full answer at the hint stage (the existing protocol checks in `src/safeguards/protocol_checks.py` do a similar job today).
6. **Several Books** (decided): a lecture may take assets from several Books of the same Course; the concept graph (step 1) is built over all of them, and each lesson keeps a link to its source Book.
7. **Book changed** (decided): a new or edited asset in a lecture's Books rebuilds the lecture automatically and the user is told what changed; proposal: done lessons keep their status unless their assets changed, and the schedule follows the rebuilt lessons.
8. Reuse from the removed chat lesson mode: its unit-quiz flow and its protocol checks (`src/orchestrator/teaching.py`, `src/safeguards/protocol_checks.py`).

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `MAX_LECTURE_MIN` | 90 | split longer lectures into parts |
| `MAX_UNIT_MIN` | 180 | split bigger units |
| `LESSON_MIN`, `LESSON_MAX` | 20, 60 | lesson size in measured minutes |
| `UNIT_QUIZ_N`, `UNIT_PASS` | 5, 0.7 | unit quiz size and pass mark |
| `PRACTICE_EVERY` | 1 per section | minimum practice items |
| `REUSE_MIN_SIM` | 0.5 | similarity to reuse an asset for a gap |

## Confidence score
Share of the lecture made of existing (reused) assets × share of prerequisite arrows with high confidence.

## AI check
AI's new or refined assets are checked: refined text must keep the original's key terms and numbers (like the existing reword check); new assets must be about the gap concept (key-term overlap). The order proposed by AI is kept only if it breaks fewer prerequisite arrows than the algorithm's ([[A17 AI referee]]).

## Connections
- Fed by: [[A02 Organize and connect]], [[A01 Asset measurement]], [[A08 Weak-point detection]], [[A13 File to Book conversion]], [[A20 Butler commands]].
- Feeds: whiteboard, [[A07 Question generation]] (new practice), [[A01 Asset measurement]] (new assets get measured).

## Existing code
Chat lesson mode (`src/orchestrator/teaching.py`, `LessonStateRow`) is replaced by Lecture ([[Removed features]]); its "unit quiz" idea and protocol checks may be reused.

## Benchmark & tests
- Students compare lectures ordered by the algorithm vs random vs file order (which is easier to follow).
- Tests: protected asset never changed; every new asset is marked AI-written; order never puts an asset before one it depends on (when no cycle).

## Limitations
- Depends on explicit definitions to find prerequisites.
- Several valid orders exist; the tie-breaking is a choice, not a truth.

## What the research says
- Prerequisite structures are modelled as directed acyclic graphs and ordered with **topological sort**; real graphs allow many valid orders and arbitrary tie-breaking can impose a false order ([course-prerequisite networks, arXiv 2210.01269](https://arxiv.org/pdf/2210.01269), [ITB paper](https://informatika.stei.itb.ac.id/~rinaldi.munir/Stmik/2024-2025/Makalah2025/Makalah-IF2211-Strategi-Algoritma-2025%20(68).pdf)).
- Extracting prerequisite relations from textbooks to build knowledge maps is an active research topic ([CEUR-WS paper](https://ceur-ws.org/Vol-2384/paper02.pdf)).
