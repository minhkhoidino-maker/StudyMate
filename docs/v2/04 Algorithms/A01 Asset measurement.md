---
tags: [algorithm, Q2]
id: A01
status: approved
---
# A01 Asset measurement (length · difficulty · complexity · completion time)

> [!abstract] In one sentence
> When an asset is added to a Book, read its content and give it four numbers: **how much** there is, **how hard** it is, **how complex** it is and **how long** it takes to learn. These are the foundation data for stars, the schedule and exams.

## Decided by the lead
- The four steps, in order: **length → difficulty → complexity → completion time** ([[Algorithms]] item 1, confirmed 2026-12-10).
- "I need you to develop an algorithm that could calculate this so it's the foundation data for other functions" ([[Algorithms]]).
- Blended with the user's own 5-level rating → [[A10 Rating blend]] ([[Measurements]]).
- AI may "help make parameters for the evaluation algorithm" ([[AI usage (API key)]] item 3) and checks low-confidence results ([[AI checking of algorithm results]], [[Decisions 2026-12-11]] D7).
- Stars for creating an asset scale with this measurement ([[Star]]).
- It runs when an asset is **created** and is **run again after every edit** (decided 2026-12-10).

## When it runs
| Event | What happens |
|---|---|
| **Asset created** — by hand, from a file or image, from exam/Quiz game mistakes, by a lecture, by AI in chat | full measurement (steps 1–7 below) |
| **Asset edited** — content added, removed or changed, image replaced, video changed | measured again; the new values replace the old ones |
| Asset only moved on the whiteboard, renamed, or its arrows changed | no new measurement (the content did not change) |

After a re-measurement (proposals, to be approved):
- **Stars**: only an **increase** in measured completion time earns more stars, and only if the effort checks pass ([[A21 Effort and luck checks]]). **Stars are never taken back** — not for a smaller asset, not for deleting it (decided 2026-12-10: stars are effort).
- **User rating**: the user's 1–5 rating is kept; [[A10 Rating blend]] recomputes the final level with the new measurement. If the measured level moves by 2 or more, the asset could suggest that the user check their rating.
- **Planner**: the Book's remaining time changes, so [[A05 Scheduling]] uses the new minutes at its next replan.
- **Exams/questions**: questions made from the old content are re-checked against the new content by [[A07 Question generation]] (support check); unsupported ones are retired.
- **AI check**: the new result goes through [[A17 AI referee]] again.
- **When exactly**: when the user closes the asset, or after a few seconds without typing — not on every keystroke (`REMEASURE_IDLE_S` below).

## Data in
| Data | From | Why |
|---|---|---|
| Asset content: text, formulas, code, quiz items, flash cards, comparison panels, links | [[Asset]] | the thing being measured |
| Text read from images | [[A03 OCR and image understanding]] | images count only through the text/shapes found in them |
| Video duration | video file metadata or link | video time is part of completion time |
| Book subject / Course | [[Book]] | compare an asset with others of the same subject |
| The user's real time spent and answers on earlier assets | [[A18 Progress aggregation]], [[A16 Answer grading]] | personal calibration of the time estimate |
| New assets, each with its format and source pages | [[A13 File to Book conversion]] | what to measure |
| Real minutes spent per asset | [[A22 Study time counting]] | personal calibration of the time estimate |
| New and copied lecture assets | [[A12 Lecture pattern]] | measure them like any asset |

## Data out
| Output | Used by |
|---|---|
| `length` (reading-equivalent words) and `length_level` 1–5 | [[A10 Rating blend]], [[A15 Star rewards]], [[A05 Scheduling]] |
| `difficulty` 0–1 and `difficulty_level` 1–5 | [[A10 Rating blend]], [[A09 Exam difficulty]], [[A07 Question generation]], [[A12 Lecture pattern]] |
| `complexity` 0–1 | [[A05 Scheduling]] (session length), [[A12 Lecture pattern]] |
| `completion_minutes` | [[A05 Scheduling]] (estimated hours of a Book), [[A06 Task understanding]] (effort), [[A15 Star rewards]] |
| `confidence` 0–1 | [[A17 AI referee]], [[A10 Rating blend]] |
| Measurements (difficulty, length) | [[A02 Organize and connect]] (easier assets first), [[A21 Effort and luck checks]] (real size of an asset) |

## Runs and storage
| | |
|---|---|
| **Runs when** | an asset is created; again after every edit (after the user stops typing); nightly re-calibration of the personal time estimate |
| **Reads** | Asset (content), AssetVersion, StudyTimeEvent (real minutes), AnswerLog |
| **Writes (where the result lives)** | measurement columns on Asset: `length`, `difficulty`, `complexity`, `completion_minutes`, levels, `confidence` |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    A[Asset created] --> N[1 · Normalize content into units]
    E[Asset content edited] --> N
    N --> L[2 · Length]
    L --> D[3 · Difficulty]
    D --> C[4 · Complexity]
    C --> T[5 · Completion time]
    T --> P[6 · Personal calibration]
    P --> V[7 · Map to 1–5 levels + confidence]
    V --> R{AI available?}
    R -- yes --> AI[A17 AI referee]
    R -- no --> S[Save]
    AI --> S
```
1. **Normalize** the asset into countable units: words of text, formulas, code lines, images, table cells, quiz items, flash cards, comparison panels, video minutes, links.
2. **Length** = a weighted sum of units turned into "reading-equivalent words" (a formula is worth more than a word because it takes longer to read).
3. **Difficulty** (how hard to *understand*): from surface features that readability research uses for Vietnamese and English — average sentence length, share of long/rare terms, share of technical key terms (key terms found with a YAKE-style extractor), formula and code density. Each feature is turned into a z-score against the other assets of the same Course, combined with weights, and squashed to 0–1 with a logistic function.
4. **Complexity** (how many ideas must be held together): based on *element interactivity* from cognitive load theory — count distinct key concepts, how often several of them appear in the same sentence (a concept co-occurrence graph and its density), depth of headings/nested lists, numbered multi-step procedures, and links to other assets that must be known first.
5. **Completion time** = reading time + practice time + video time:
   - reading minutes = `length / wpm_effective`, where `wpm_effective = WPM_BASE × (1 − SLOWDOWN × difficulty)`;
   - practice minutes = quiz items × `MIN_PER_QUESTION` + flash cards × `MIN_PER_CARD`;
   - video minutes = duration × `VIDEO_FACTOR` (pausing, rewinding);
   - total × `(1 + COMPLEXITY_FACTOR × complexity)`.
6. **Personal calibration**: when the user has finished some assets, keep a running average (EWMA) of `actual time / predicted time` for this user and multiply future estimates by it.
7. **Levels and confidence**: map length and difficulty to 1–5 levels using the quantiles of all assets of the user (so "level 3" means "typical for you"), then compute the confidence score (below).

## Parameters (starting values are proposals — benchmark first)
| Name | Start | Meaning |
|---|---|---|
| `WPM_BASE` | 238 | adult silent reading rate for non-fiction (research below) |
| `SLOWDOWN` | 0.5 | at difficulty 1, reading is half as fast |
| `W_FORMULA`, `W_CODE_LINE`, `W_IMAGE`, `W_TABLE_CELL` | 15, 10, 50, 3 | reading-equivalent words per unit |
| `MIN_PER_QUESTION`, `MIN_PER_CARD` | 1.0, 0.5 | practice minutes |
| `VIDEO_FACTOR` | 1.5 | minutes per video minute |
| `COMPLEXITY_FACTOR` | 0.5 | at complexity 1, time × 1.5 |
| difficulty feature weights | equal | tuned on a labelled set |
| `CALIBRATION_ALPHA` | 0.2 | how fast personal calibration follows new data |
| `MIN_UNITS_FOR_CONFIDENT` | 150 words | below this, confidence is capped |
| `REMEASURE_IDLE_S` | 5 s | after an edit, wait this long without typing (or until the asset is closed) before measuring again |

## Confidence score
`confidence = coverage × size × calibration`, each 0–1:
- **coverage**: share of the asset that the algorithm could actually read (an image that OCR gave up on lowers it);
- **size**: grows with length up to `MIN_UNITS_FOR_CONFIDENT` (a 10-word asset is hard to judge);
- **calibration**: grows with how many of the user's assets have real time data (cold start = 0.5).

## AI check
AI receives the asset text (or a summary when long), the four values and the features used. It returns its own four values with a short reason. Which one is kept is decided by [[A17 AI referee]]; for this algorithm the **verifier** is the user's real data: after the user studies the asset, the value closer to the real time and the real answer accuracy "wins", and those wins are counted per confidence bucket to learn when AI is better.

## Connections
- Fed by: [[A13 File to Book conversion]], [[A03 OCR and image understanding]], [[A18 Progress aggregation]], [[A16 Answer grading]], [[A22 Study time counting]], [[A12 Lecture pattern]].
- Feeds: [[A10 Rating blend]] → [[A15 Star rewards]], [[A05 Scheduling]], [[A09 Exam difficulty]], [[A07 Question generation]], [[A12 Lecture pattern]], [[A06 Task understanding]], [[A02 Organize and connect]] (ordering by difficulty), [[A21 Effort and luck checks]].

## Existing code
- Nothing measures content today. Text extraction exists in `src/library/parsing.py`.
- `src/exams/grading.py` has `key_words()` and `normalize()` (diacritics folding) that can be reused for term counting.

## Benchmark & tests
- **Labelled set**: 50–100 real assets (Vietnamese and English, several subjects) with the time a student really needed and a 1–5 difficulty rating from students.
- Metrics: mean absolute error of minutes; Spearman rank correlation of difficulty with student ratings; per-language results.
- Tests: empty asset, image-only asset, video-only asset, very long asset, same text in VI and EN gives similar levels, adding text never lowers length; editing content triggers a new measurement while moving/renaming does not; typing does not trigger a measurement on every keystroke.

## Limitations
- Surface features do not understand meaning: a short definition of a deep idea can look "easy".
- Difficulty depends on the learner (an expert finds it easy), which is why calibration and [[A10 Rating blend]] exist.
- Reading-rate research is for English adults; Vietnamese and technical text may be slower.

## What the research says
- Average adult silent reading is about **238 words/minute** for non-fiction (260 fiction), most people 175–300; the popular "300 wpm" is too high — Brysbaert 2019 meta-analysis of 190 studies ([BPS summary](https://www.bps.org.uk/research-digest/most-comprehensive-review-date-finds-average-persons-reading-speed-slower), [paper PDF](https://reader.ku.edu/sites/reader/files/2024-01/How%20many%20words%20do%20we%20read%20per%20minute%20(1).pdf)).
- Vietnamese readability research is sparse; it uses sentence length, word length, text length and part-of-speech features, and newer work mixes statistical and semantic features ([Le et al. 2024, arXiv](https://arxiv.org/abs/2411.04756), [Assessing Vietnamese Text Readability](https://ftp.saiconference.com/Downloads/Volume11No8/Paper_14-Assessing_Vietnamese_Text_Readability.pdf)).
- Cognitive load theory measures task complexity by **counting interacting elements**; the same material is complex for novices and simple for experts ([Educational Psychology Review 2023](https://link.springer.com/article/10.1007/s10648-023-09782-w)).
- YAKE extracts key terms from a single document without dictionaries or training ([YAKE on GitHub](https://github.com/LIAAD/yake)).
