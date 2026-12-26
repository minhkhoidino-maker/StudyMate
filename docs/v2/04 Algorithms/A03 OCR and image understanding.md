---
tags: [algorithm, Q1]
id: A03
aliases: [A11 OCR give-up rule]
status: approved
---
# A03 OCR and image understanding (+ A11 give-up rule)

> [!abstract] In one sentence
> Read the text, boxes and arrows in an image with a local algorithm first; measure how well it went; only when the measurements say "I can't read this" does the image go to AI.

## Decided by the lead
- "OCR + understanding content in image, for example: kinds of chart, riddle, blueprint, …" ([[Algorithms]] item 3).
- OCR reads **text and shapes/blocks** (chữ và hình, khối) ([[Draft mind map (transcription)]]).
- **Algorithm first, AI helps**, with "a clear measurement of when OCR gives up and gives it to AI" ([[Q1 Information]]).
- Image → Book has **no "solely by AI" option** ([[Book]]).
- Every result is still checked by AI when AI is available ([[AI checking of algorithm results]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> **Engine chosen on 2026-12-11** ([[Decisions 2026-12-11]] D12): **PaddleOCR (PP-OCR + PP-Structure) + VietOCR**, OpenCV for shapes; RapidOCR if PaddleOCR will not install. The list below is kept for history.
> **Engines to benchmark** (ask before installing; prefer what installs with `pip`):
> - **Tesseract** (`vie+eng`) — needs a separate program installed on the machine.
> - **PaddleOCR** — text detection + recognition; its **PP-Structure** part splits a page into text, table and figure regions and reads table structure.
> - **VietOCR** — reads Vietnamese text lines (diacritics, and handwriting) from the boxes PaddleOCR detects.
>
> **Shapes and blocks** (step 4) with **OpenCV**: `findContours` + `approxPolyDP` for boxes and circles, `HoughLinesP` for lines and table grids, small triangles at line ends for arrow heads. Plain algorithms, no model.
>
> PaddleOCR, PP-Structure and VietOCR are **small offline ML models, not LLMs** (PaddlePaddle / PyTorch, several hundred MB): say so when presenting. Hand-drawn wobbly shapes, curved or dashed arrows stay hard.
>
> **Open for the lead**: if VietOCR reads handwriting well in the benchmark, drop the approved exception "exam photo answers are AI only" ([[Conflicts check]] #13)?

## Data in
| Data | From | Why |
|---|---|---|
| Image file (PNG, JPG, WEBP) or images inside PDF/DOCX/PPTX | upload, [[A13 File to Book conversion]] | the thing to read |
| Language hint (Course language, user language) | Course / settings | choose `vie`, `eng` or both |
| Vietnamese syllable list + English word list | bundled data | check that the read words are real words |

## Data out
| Output | Used by |
|---|---|
| Text in reading order, with line/block positions | [[Asset]] (image asset text), [[A01 Asset measurement]], search, [[A07 Question generation]] |
| Diagram lines `A → B: label`, table rows | asset text (same format the current AI prompt `read_diagram` uses) |
| Image type: text page / handwriting / table / diagram / chart / photo | give-up rule, asset format choice in [[A13 File to Book conversion]] |
| Quality numbers + confidence + `gave_up` flag | [[A17 AI referee]] |

## Runs and storage
| | |
|---|---|
| **Runs when** | an image is uploaded, or found inside a file during File → Book conversion; an image asset is replaced |
| **Reads** | the image file |
| **Writes (where the result lives)** | text + positions + image type + `gave_up` on the image Asset; RefereeLog when it goes to AI |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    I[Image] --> P[1 · Clean up: grey, straighten, contrast, enlarge]
    P --> T[2 · Guess image type]
    T --> O[3 · OCR words + confidence]
    O --> S[4 · Find boxes, lines, arrows, table grid]
    S --> R[5 · Rebuild reading order / A→B lines / table rows]
    R --> G{6 · Give-up rule}
    G -- readable --> AIC{AI available?}
    G -- gave up --> AIG{AI available?}
    AIC -- yes --> REF[A17 referee: keep OCR unless AI better]
    AIC -- no --> SAVE[Save OCR result]
    AIG -- yes --> AIR[AI reads it; result checked by simple rules]
    AIG -- no --> MARK[Keep image, mark 'could not read']
```
1. **Clean up**: greyscale, deskew, binarize (Otsu), upscale small images.
2. **Image type** with cheap measurements: share of the area covered by text boxes, number of long straight lines (tables, diagrams), colour variety (charts, photos), detected rectangles and arrow heads.
3. **OCR**: a local engine (Tesseract with `vie+eng`, PaddleOCR, or PaddleOCR detection + VietOCR recognition — benchmarked on real files; ask before installing). Keep every word's confidence (0–100).
4. **Shapes**: contour detection for rectangles/circles, line detection for arrows and table grids.
5. **Rebuild**: text in reading order; for diagrams, text inside each box + arrows between boxes → `A → B: label` lines; for tables, grid → Markdown rows.
6. **Give-up rule (A11)** — hand over to AI if **any** of these is true:
   - mean word confidence < `T_MEAN`;
   - share of words with confidence < `T_WORD` is above `T_LOW_SHARE`;
   - share of words found in the VI/EN word lists < `T_DICT`;
   - image type is *chart*, *photo without text*, or a *diagram/blueprint* where fewer than `T_LINKED` of the arrows could be tied to two boxes;
   - text covers less than `T_TEXT_AREA` of the image but the image is not empty (mostly drawing).

## Parameters (proposals — must be tuned on a labelled sample)
| Name | Start | Meaning |
|---|---|---|
| `T_MEAN` | 80 | mean word confidence needed |
| `T_WORD`, `T_LOW_SHARE` | 60, 0.2 | at most 20 % of words under 60 |
| `T_DICT` | 0.85 | share of real words |
| `T_LINKED` | 0.7 | share of arrows tied to two boxes |
| `T_TEXT_AREA` | 0.1 | below this, the image is mostly drawing |

## Confidence score
`confidence = mean_confidence/100 × dict_share × structure_score`, where `structure_score` is the share of arrows/table cells that could be placed (1 for plain text pages).

## AI check
- **Readable** images: AI receives the image and the OCR result; the referee keeps OCR unless AI's text has a clearly higher real-word share and keeps the same numbers/formulas (numbers must not change) ([[A17 AI referee]]).
- **Gave up**: AI's reading is used, still checked by the same word-list rule; the asset records that AI read it.
- Logged both ways; hidden from the user.

## Connections
- Fed by: uploads, [[A13 File to Book conversion]].
- Feeds: [[A01 Asset measurement]], [[A07 Question generation]], [[A13 File to Book conversion]] (format detection).

## Existing code
- Today images are read **by AI only**: `src/library/service.py` with prompts `read_handwriting.md` and `read_diagram.md`; `src/library/parsing.py` extracts embedded images (≥ 200×150 px, deduplicated). These prompts' output format is a good target format for step 5; the AI path becomes the "AI helps" branch.
- No local OCR library is installed (`requirements.txt` has only `pypdf` and `python-docx`).

## Benchmark & tests
- Labelled set: 30+ images per type (printed VI, printed EN, handwriting, tables, diagrams, charts, photos).
- Metrics: character error rate, word error rate, share of correct give-ups (gave up when the text really was wrong), time per image.
- Plot word confidence against correctness to choose the thresholds (see research).

## Limitations
- Handwriting and Vietnamese diacritics are hard for local OCR.
- Charts and riddles need meaning, not just text: these will usually go to AI.
- A high confidence can still be wrong; the dictionary check reduces this but does not remove it.

## What the research says
- Tesseract supports Vietnamese but accuracy is limited by diacritics and noise ([Vietnamese document analysis survey 2025](https://arxiv.org/html/2506.05061v1)); PaddleOCR has been fine-tuned for Sino-Vietnamese text ([arXiv 2510.04003](https://arxiv.org/html/2510.04003v2)).
- Tesseract word confidence is 0–100; good thresholds differ by image, so they must be chosen from your own data ([Tesseract forum](https://groups.google.com/g/tesseract-ocr/c/SN8L0IA_0D4)).
- Vendors warn a high confidence can still be wrong and suggest sending low-confidence fields to a second check ([Huawei Cloud OCR FAQ](https://support.huaweicloud.com/en-us/ocr_faq/ocr_01_0080.html)).
