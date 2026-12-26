---
tags: [plan, core-object, Q1, Q4]
---
# Asset

> [!quote]- Your original draft text (kept as you wrote it)
> Asset will be the learning references made by either hand or AI, also can be images, videos, ....
> There will be different forms for user to create distinct ways of learnings.
> Format:
> - Text box: A box for user to write anything they want to in
> - Quiz/question: There have 2 panels, the left side for question and the right side for answer.
> - Comparison: There have 2 to 4 equal panels for user needs to compare knowledges/variations
> - Flash card: 2 panels, one hold 1/3 space on the top for word/name/event and one for explanation.
> - Image space: put image
> - Video space: put video
> - graph(like in obsidian)
> - links
> Each asset format have to design so other feature/module/function/algorithm can take data from its easily.
>
> Asset can be create through results of other module like Exam, schedule, ... and AI(like question created by AI). AI can create assets(including all format) base on chatting session with user permission(this feature will only be use if the users command AI to create, not by hallucinating).

## What an asset is
An asset holds **the student's knowledge**: learning references made by hand or by AI. It **collects documents** (lecture, image, file, text, video) and comes in **formats** that give different ways of learning ([[Draft mind map (transcription)]]). Assets live on a Book's whiteboard ([[Book]]).

## Formats
| Format | Layout | Details |
|---|---|---|
| **Text box** | one box | **Markdown** formatting, **math formulas (LaTeX — the app already renders KaTeX)**, **code blocks** |
| **Quiz / Q&A** | 2 panels: question left, answer right | the **answer can be hidden** |
| **Comparison** | 2 to 4 equal panels | each panel: *picture* box on top, *detail* lines below; used to compare data, documents, answers — and to **grade essays and fill-in-the-blank** (graded by the algorithm, checked by AI: [[A16 Answer grading]]) |
| **Flash card** | top 1/3: word/name/event (*Definition*); bottom: explanation (*answer*) | a **data asset** that holds a term and its right answer; **exams and quizzes make questions from it** — the card itself is not answered or self-marked (clarified 2026-12-10) |
| **Image space** | an image | text and diagrams read by [[A03 OCR and image understanding]] |
| **Video space** | a video | **uploaded file** or **link** |
| **Links** | list | links to **web pages** |

- "graph (like in obsidian)" is **not an asset**: it is the **graph view of the Book**, a toggle on the whiteboard ([[Book]]).
- Every open asset has a **column on the right edge where AI writes** what it wants to add; AI does not overwrite the user's content there ([[Draft mind map (transcription)]]). [[Lecture]] explanations go there too.

## Where assets come from
| Source | Details |
|---|---|
| The user | by hand |
| A file | [[A13 File to Book conversion]] — the user can also add a file's knowledge into **one specific existing asset** ([[Q1 Information]]) |
| Exams and the Quiz game | **wrong answers become Quiz / Flash card assets** in the related Book ([[Exam module]], [[Quiz game]]) |
| The schedule | a **"Session note"** button after each mission creates a Text box asset (what was studied, the time, the user's notes) — only when the user presses it (answer sheet 2026-12-10) |
| [[Lecture]] | new assets for gaps, or refined assets (a **copy** when the user said not to touch the original) |
| AI in chat | **only when the user commands it**, with permission; all formats allowed |
| Web link | pasting a link creates a **Links** asset (answer sheet) |
| Anki / Quizlet export (CSV) | imported as **Flash card** assets (answer sheet) |

## More decisions (2026-12-10)
- An asset belongs to **one Book only**; it can be **copied** to another Book.
- **AI column → content**: an **"accept" button** moves an AI note into the asset's content (saved as a new version).

- Each asset **shows its measured time and level** (e.g. "~25 min, level 3") ([[A01 Asset measurement]]).

- **Comparison grading**: the **user marks one panel as the reference**; the others are graded against it ([[A16 Answer grading]]).
- **Flash cards** are **not self-marked**: right/wrong only happens when an exam or quiz asks a question made from the card (clarified 2026-12-10; this replaces an earlier "flip + self-mark" note).

## Version history (decided 2026-12-10)
Every change to an asset — by the user, AI or the butler — **saves a version**; an older version can be restored. Versions are **kept for 30 days**. In a shared Book, the version shows who made the change.

## Scheduling an asset
The user can choose to **schedule one asset on its own** (without its whole Book): asked at creation ("Add to schedule?"), changeable later on the asset page ([[Scheduling algorithm#Part C — schedule Books]]).

## What happens to every asset
- It is **measured when created and again after every edit**: length, difficulty, complexity, completion time ([[A01 Asset measurement]]), blended with the user's 5-level rating ([[A10 Rating blend]], [[Measurements]]).
- Creating it earns stars **scaled by that measurement** ([[A15 Star rewards]]).
- Questions are made from it ([[A07 Question generation]]); it is connected to related assets ([[A02 Organize and connect]]).

## "Easy for other algorithms to read" — proposed data shape
Your rule: *each asset format has to be designed so other features/algorithms can take data from it easily.* Proposal (the executing Claude refines it with `AGENTS.md` schema rules):

| Field (all formats) | Meaning |
|---|---|
| `id`, `book_id`, `format`, `title` | identity |
| `created_by` | `user` / `file` / `exam` / `quiz_game` / `lecture` / `ai_chat` / `schedule` / `web_link` / `import` |
| `protected` | "don't touch" flag for AI ([[Lecture]]) |
| `source` | file id + pages, URL, exam id … (for citations) |
| `ai_notes` | the right-edge AI column |
| `measure` | length, difficulty, complexity, completion minutes, levels, confidence ([[A01 Asset measurement]]) |
| `user_rating` | 1–5 hard, 1–5 long ([[A10 Rating blend]]) |

| Format | Content fields |
|---|---|
| Text box | `markdown` |
| Quiz | `items: [{question, answer, answer_hidden}]` |
| Comparison | `panels: [{title, image, details}]` (2–4) + optional `reference_panel` for grading |
| Flash card | `cards: [{front, back}]` — no `last_result`: right/wrong lives in the answer log when an exam or quiz asks a question made from the card (answer sheet) |
| Image | `file`, `ocr_text`, `diagram_lines`, `image_type`, `read_by` (`ocr` / `ai`) |
| Video | `file` or `url`, `duration_s` |
| Links | `links: [{url, title}]` |

Every format also exposes a **plain-text view** (one function) so [[A01 Asset measurement]], [[A07 Question generation]] and [[A19 Chat context retrieval]] can read any asset the same way.

## Algorithms used
[[A01 Asset measurement]] · [[A02 Organize and connect]] · [[A03 OCR and image understanding]] · [[A07 Question generation]] · [[A10 Rating blend]] · [[A13 File to Book conversion]] · [[A15 Star rewards]] · [[A16 Answer grading]] · [[A19 Chat context retrieval]]
