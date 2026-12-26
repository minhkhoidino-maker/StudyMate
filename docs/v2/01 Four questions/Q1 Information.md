---
tags: [plan, Q1]
---
# Q1. How should this project receive information to guide/teach a student?

The main purpose of Q1 is to take as much as information from users(students) for [[Q2 Teaching]]

First, I'm changing how the students would create their works on the project. 

A new tool '[[Book]] and [[Asset]]', by using this tool student can create their references and lessons on a visible platform. This actively help student to develop their own study place.

[[Book]] hold fundamental details like: number of assets, time, deadline, name, description, ...
[[Asset]] hold the knowledge of an student.

All of the information will become importance numbers for other algorithms.

> [!note] Clarified with you (2026-12-10)
> - Book "time" = **date created**.
> - Which information becomes which number, for which algorithm: [[Data flow map#2a. Data the user gives]].

## Where the information comes from
Source: mind map node *Data (Dữ liệu)*, see [[Draft mind map (transcription)#1.1 Data (Dữ liệu)]].

```mermaid
flowchart TD
    D[Data] --> U[User]
    D --> AI[AI]
    D --> F["File (.md, .pdf, .docx, …)"]
    U --> A[Asset] --> B[Book]
    AI --> S["AI as a knowledge source<br/>when the user has no material"]
    F --> B
```

### 1. User — three cases
| Case | What happens |
|---|---|
| **Has a file** | Ask the user whether to create a **Book** or an **Asset**. If Asset → the user chooses which Book. The user may also want to add the file's knowledge into **one specific existing asset**; this choice must be offered clearly. |
| **No file** | AI goes online, looks things up and compiles a course (giáo trình) for the user. The result is a **new Book with one asset per chapter**. |
| **Special file** | Files that are not lecture files, such as images, code files, … that the user wants to learn. |

> [!note] What already exists in the code (checked 2026-12-10)
> - *No file*: chat already writes a web course: `src/orchestrator/course.py` with prompt `src/ai/prompts/course_from_web.md`. Today it saves one Markdown file into the Library folder "Giáo trình tự soạn". The search and writing can be reused; **the saving must change to create a Book with one asset per chapter.**
> - *Special file*: the Library already accepts code files and photos (PNG, JPG, WEBP): `src/library/service.py`. Pictures are read by **AI only** (`read_handwriting`, `read_diagram` prompts). This must change, see OCR below.

#### The "has a file" dialog
```mermaid
flowchart TD
    UP[User adds a file] --> Q{Create what?}
    Q -- Book --> NB[New Book: file cut into assets<br/>A13 File→Book]
    Q -- Asset --> PB[Choose the Book] --> NA["New asset(s) in that Book"]
    Q -- Add to an existing asset --> PA[Choose the asset] --> MG[File's knowledge appended to it]
    NB --> C{Fitting Course?}
    C -- no --> UN["'Unsorted' Course"]
```

#### Special files (proposal, from what the app accepts today)
| File | Becomes |
|---|---|
| Image (photo, scan, diagram) | Image asset; text and shapes read by [[A03 OCR and image understanding]] |
| Code file | Text asset with the code in a code block (language kept) |
| Spreadsheet (.xlsx) | Table, flash cards or quiz, by its columns ([[A13 File to Book conversion]]) |
| Video / video link | Video asset |
| Plain text (.txt) | Text asset (answer sheet) |
| CSV (.csv) | like a spreadsheet: table, flash cards or quiz by its columns (answer sheet) |
| OpenDocument (.odt, .odp) | like DOCX / PPTX (answer sheet) |
| Notebook (.ipynb) | Markdown cells → text, code cells → code blocks (answer sheet) |

### 2. AI
AI is trained on a lot of data, so it can still be a **source** of knowledge for the user (used in the *no file* case).

### 3. File
- Adding a file automatically creates a Book (or Asset, per the *has a file* choice above).
- Add more formats. Decided additions: **Excel (.xlsx)**, **video upload**, **video by link**. Video goes into the Video-space asset ([[Asset]]).
- A file can be turned into a Book with algorithms alone or with AI help ([[Book]]).

### 4. OCR (images)
- **Algorithm first, AI helps.** A local OCR algorithm reads text and shapes/blocks; AI is called when the algorithm cannot understand the content (charts, riddles, blueprints, … — [[Algorithms]] item 3).
- There must be a **clear measurement of when OCR gives up and hands over to AI** — proposed rule (mean word confidence, share of low-confidence words, share of real words, image type): [[A03 OCR and image understanding#Workflow]].
- Like every algorithm, its result is still checked by AI when AI is available ([[AI checking of algorithm results]]).

## Library is replaced
The Library module is replaced by Books ([[Book]]). Uploaded files live inside Books, and chat still cites them. Old Library files of existing users are **dropped** ([[Removed features]]).

## Algorithms used
[[A13 File to Book conversion]] · [[A03 OCR and image understanding]] · [[A01 Asset measurement]] (every new asset is measured) · [[A17 AI referee]]
