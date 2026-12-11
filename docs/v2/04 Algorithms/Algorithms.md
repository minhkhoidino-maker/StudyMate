---
tags: [plan, algorithm, index]
---
# Algorithms

> [!info] How this note is organized
> Your original text is kept at the bottom, under **Your original note**. Above it is the full list. Each algorithm has its own detailed note in the `Algorithms/` folder: start with [[_How to read these notes]]. The data moving between algorithms is drawn in [[Data flow map]].

> [!tip] How the algorithms work together
> [[System logic]] tells the whole system as 6 step-by-step flows (data taken → what the algorithm does → result → where it goes), for the report. Each algorithm note has a **Runs and storage** table; [[Data flow map]] has the full data table.

## The list
| # | Algorithm | Main question it answers | Serves |
|---|---|---|---|
| 1 | [[A01 Asset measurement]] | How long, hard, complex and time-consuming is this asset? | Q2 |
| 2 | [[A02 Organize and connect]] | Which assets belong together, and where should they sit? | Q2, Q4 |
| 3 | [[A03 OCR and image understanding]] | What text, boxes and arrows are in this image? | Q1 |
| 4 | [[A04 Star milestones]] | How many stars make a "good" day or week? | Q3 |
| 5 | [[A05 Scheduling]] | When should the user study what? | Q2 |
| 6 | [[A06 Task understanding]] | Which Book is this task about, and how big is it? | Q2 |
| 7 | [[A07 Question generation]] | Which questions test this asset? | Q2 |
| 8 | [[A08 Weak-point detection]] | Where is the user weak? | Q2, Q3 |
| 9 | [[A09 Exam difficulty]] | How hard is this exam, and how many stars is it worth? | Q2, Q3 |
| 10 | [[A10 Rating blend]] | How to combine the user's 5-level rating with the algorithm's? | Q3 |
| 11 | OCR give-up rule → part of [[A03 OCR and image understanding]] | When does OCR hand an image to AI? | Q1 |
| 12 | [[A12 Lecture pattern]] | In what order should a Book be taught, and what is missing? | Q2 |
| 13 | [[A13 File to Book conversion]] | How to cut a file into assets of the right format? | Q1 |
| 14 | [[A14 Question picker]] | Which question comes next in the Quiz game? | Q2 |
| 15 | [[A15 Star rewards]] | How many stars does each action give? | Q3 |
| 16 | [[A16 Answer grading]] | Is this answer right, and how sure are we? | Q2 |
| 17 | [[A17 AI referee]] | Is AI's result better than the algorithm's? | all |
| 18 | [[A18 Progress aggregation]] | What goes into Daily, Weekly and the streak? | Q3 |
| 19 | [[A19 Chat context retrieval]] | Which parts of an attached Book answer the chat question? | Q2 |
| 20 | [[A20 Butler commands]] | What does the user want the butler to do, and did they agree? | all |
| 21 | [[A21 Effort and luck checks]] | Is this asset real work, and was this right answer knowledge or luck? | Q3 |
| 22 | [[A22 Study time counting]] | How many minutes did the user really study? | Q3 |
| 23 | [[A23 Notification timing]] | When should a reminder be sent so it is useful, not spam? | Q2, Q3 |

Items 1–4 are the lead's; 5–13 came from the mind map and the lead's answers; 14–21 and 22–23 were added by Claude on 2026-12-10 as missing pieces ("fill it for me … find any missing pieces"). All designs were **approved on 2026-12-10** on the answer sheet [[Answer sheet decisions]]; every number in them is a **starting value** fixed by its benchmark.

```mermaid
flowchart LR
    subgraph Q1[Q1 · Data]
        A13[A13 File→Book] --- A03[A03 OCR]
    end
    subgraph Q2[Q2 · Analyze]
        A01[A01 Measure] --> A10[A10 Blend]
        A02[A02 Organize]
        A06[A06 Task link]
        A07[A07 Questions] --> A14[A14 Picker]
        A16[A16 Grading] --> A08[A08 Weak points]
        A05[A05 Schedule]
        A12[A12 Lecture]
        A19[A19 Chat context]
        A09[A09 Exam difficulty]
        A20[A20 Butler commands]
    end
    subgraph Q3[Q3 · Progress]
        A21[A21 Effort + luck] --> A15[A15 Stars] --> A04[A04 Milestones] --> A18[A18 Progress]
    end
    A17{{A17 AI referee}}
    Q1 --> Q2 --> Q3
    A17 -. checks .- Q1
    A17 -. checks .- Q2
    A17 -. checks .- Q3
```

> [!important] Every algorithm on this list
> - has a **confidence score** and **measurements of when AI does better**; its result is checked by AI when AI is available ([[AI checking of algorithm results]], [[A17 AI referee]])
> - needs a **benchmark, detailed limitations and test cases** ([[AI instruction]])
> - New algorithms the executing Claude finds are proposed to you first.

> [!check] The 4 steps of item 1 (confirmed by you, 2026-12-10)
> 1. **Length**: how much knowledge is in the asset
> 2. **Difficulty**: how hard it is to understand
> 3. **Complexity**: how complex it is
> 4. **Completion time**: how long it takes to learn
>
> These are the same four values as in [[Q2 Teaching]] and [[Measurements]].

## Your original note
> [!quote] Original text (kept as you wrote it)
> A list of algorithms of Q1, Q2, Q3, Q4 and there connections to other(this list will not be sort):
> 1. Measure how hard/long a assets is
> 2. organize algorithms to put asset and connect them rightfully(connect to 1. for information)
> 3. OCR + understanding content in image, for example: kinds of chart, riddle, blueprint,...
> 4. Calculate average milestone for 'Star'.
> 5.
> if there any missing algorithms so fill it for me(some will not even be mention in this description so be creative and find any missing pieces)
>
> Explain for 1.
> When adding an asset into a book, this algorithms will do 4 step:
> measuring how much is this knowledge -> how hard/complex to understand this knowledge -> how long its took to learn this knowledge. I need you to develop a algorithms that could calculate this so its be the foundation data for other functions.
