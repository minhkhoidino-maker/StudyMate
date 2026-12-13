---
tags: [algorithm, Q1]
id: A13
status: approved
---
# A13 File → Book / Asset conversion

> [!abstract] In one sentence
> Read a file's structure (headings, slides, sheets, Q&A patterns, tables, images), cut it into right-sized pieces, and turn each piece into the asset format that fits it — quiz, flash card, comparison, text, image, video or link.

## Decided by the lead
- A file can be turned into a Book with algorithms alone or with AI help ([[Book]]).
- **Has a file** → ask: create a **Book** or an **Asset**; for an Asset choose the Book, or add the knowledge to **one existing asset** ([[Q1 Information]]).
- **No file** → web course becomes a **Book with one asset per chapter** ([[Q1 Information]]).
- New formats: **Excel (.xlsx)**, **video upload**, **video by link** ([[Q1 Information]]).
- Each asset format must be designed so other algorithms can take data from it easily ([[Asset]]).
- A Book with no fitting Course goes into the **"Unsorted" Course** ([[Book]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> Extra file kinds: **.txt, .csv, .odt, .odp, .ipynb** ([[Q1 Information]]).

## Data in
| Data | From | Why |
|---|---|---|
| File: PDF, DOCX, PPTX, ODP, TXT, MD, code, images, **XLSX**, **video** | upload | content |
| User's choice: new Book / new Asset in Book X / merge into asset Y | upload dialog | where it goes |
| Web course Markdown (`## Chương N` chapters) | chat web course | no-file case |
| Image text | [[A03 OCR and image understanding]] | images inside files |
| A file attached to the butler | [[A20 Butler commands]] | same input as the upload dialog |

## Data out
| Output | Used by |
|---|---|
| Book (if chosen) with assets, each with a format and its source pages | [[Book]], [[A01 Asset measurement]], [[A02 Organize and connect]] |
| Source order and heading tree | [[A02 Organize and connect]], [[A12 Lecture pattern]] |
| Images inside files | [[A03 OCR and image understanding]] (read them) |

## Runs and storage
| | |
|---|---|
| **Runs when** | a file is uploaded: new Book, into a Book, or merged into an asset |
| **Reads** | the uploaded file |
| **Writes (where the result lives)** | Book, Asset (format, source pages, source order) |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    F[File] --> CH{User choice}
    CH --> X[1 · Extract text + structure per file type]
    X --> H[2 · Heading tree]
    H --> SP[3 · Split into pieces of the right size]
    SP --> FM[4 · Choose a format per piece]
    FM --> PL{Where}
    PL -- new Book --> NB[Book + assets]
    PL -- asset in Book --> NA[One asset in chosen Book]
    PL -- merge --> MG[Append as a new section of the chosen asset]
    NB --> M[A01 measure each asset]
    NA --> M
    MG --> M
```
1. **Extract**:
   - PDF: text with font sizes (existing `pypdf` parsing); DOCX: paragraph styles; PPTX/ODP: one slide = one unit, slide title = heading; MD: `#` headings; code files: one code block; images: [[A03 OCR and image understanding]];
   - **XLSX** (new): each sheet → a table; detect a 2-column "term | definition" sheet (→ flash cards) or "question | answer" (→ quiz);
   - **Video upload**: duration and title from metadata → one video asset; **video link**: one video asset with the link.
2. **Heading tree**: native outline/styles first; for PDFs without them, font-size clustering — the most common size is body text, larger clusters are heading levels, with guards against running headers and one-off big text.
   - **Slide decks exported to PDF** (the largest text of ≥ 60 % of the pages, at least 3, has one heading size): only that size and larger are headings, so bullets of any size are text; numbered lines "2.1. …" inside a slide are sub-headings; a title drawn after text that lies below it moves up; two titles are never joined into one; the same slide shown again ("Contents") is kept once; slides that go on under the same title ("… (tt)") are one section; shadow text that repeats every run of words ("int int a, b; a, b;") is said once when ≥ 30 % of the lines are like that; blank one-colour pictures are skipped.
3. **Split** at the heading level whose pieces best fit `PIECE_MIN`–`PIECE_MAX` reading-equivalent words (measured like [[A01 Asset measurement]]); too-big pieces split further at paragraphs; too-small pieces merge with the next. A piece that joined two sections of one level is named after both ("A · B"); of three or more, after the one with over half the words, else the first. Pictures are named "Section (p. 3)"; a quiz or card set named like another piece adds its first terms.
4. **Format** per piece by patterns:
   - "Câu 1 / Question 1 … Đáp án / Answer …" → **Quiz**;
   - lines "term: definition" or 2-column term tables → **Flash cards**;
   - tables with 2–4 columns describing the same properties of different things → **Comparison**;
   - picture → **Image**; video → **Video**; URL list → **Links**;
   - everything else → **Text box** (Markdown, formulas and code kept).
5. Web course chapters (`## Chương N` / `## Chapter N`) → one asset per chapter directly.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `PIECE_MIN`, `PIECE_MAX` | 150, 1200 words-equivalent | asset size range |
| heading guards | ≥ 2 % of characters at a size to be a heading level; text repeated on > 50 % of pages = running header | |
| Q&A / term patterns | VI + EN lists | format detection |

## Confidence score
Per piece: how clearly the format pattern matched (share of lines fitting the pattern) × heading-tree confidence (native outline = 1, font clustering lower).

## AI check
AI receives the outline and format choices (not the whole file) and may propose another split or format. The referee keeps AI's version only if no text is lost (all source characters still assigned), pieces stay within the size range, and formats pass the asset's structure checks ([[A17 AI referee]]).

## Connections
- Fed by: [[A03 OCR and image understanding]], [[A20 Butler commands]].
- Feeds: [[A01 Asset measurement]], [[A02 Organize and connect]], [[A07 Question generation]], [[A12 Lecture pattern]], [[A03 OCR and image understanding]].

## Existing code
`src/library/parsing.py` (PDF, DOCX, PPTX, ODP, TXT, MD, code, image extraction), `src/library/service.py` (allowed types, decoding incl. Vietnamese code page cp1258), `src/orchestrator/course.py` (web course). Library is removed, but parsing can move into the Book code ([[Removed features]]).

## Benchmark & tests
- 30 real course files: compare automatic split with a human split (boundary F1), format accuracy, no lost text.
- Tests: XLSX term sheet → flash cards; slide deck → one asset per slide group; merge appends without deleting existing content.

## Limitations
- Scanned PDFs need OCR first (slower, less accurate).
- Tables that are not comparisons can be misread as comparisons.

## What the research says
- Practical PDF heading detection: estimate body size as the most frequent font size, cluster larger sizes into heading levels, prefer the PDF's own structure tree when present, and guard against running headers and one-page artifacts ([Towards Data Science](https://towardsdatascience.com/building-document-structure-with-loop-engineering-recovering-a-pdfs-outline-from-body-typography-for-rag), [kreuzberg source](https://docs.rs/crate/kreuzberg/4.5.0/source/src/pdf/markdown/classify.rs), [pdf2md source](https://docs.rs/crate/pdf2md/0.1.0/source/src/headings.rs)).
