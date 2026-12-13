---
tags: [algorithm, Q2, Q4]
id: A02
status: approved
---
# A02 Organize and connect (whiteboard layout + asset relationships)

> [!abstract] In one sentence
> Find which assets in a Book belong together (and how), then place them on the whiteboard so related assets sit close, arrows don't cross, and the order follows learning order.

## Decided by the lead
- "organize algorithms to put asset and connect them rightfully (connect to 1. for information)" ([[Algorithms]] item 2).
- Organize button: "organize the messy workplace (use algorithms or AI)" ([[Book]]).
- The new layout is **applied at once, with Undo** ([[Book]]).
- Arrows can carry an **optional label** set by the user or an algorithm ([[Book]]).
- When AI helps organize, it **may only reposition, never change content** ([[AI usage (API key)]] item 2).
- AI job on the whiteboard: connect assets → show relationships ([[Draft mind map (transcription)]]).

> [!check] Decided (2026-12-10)
> Suggested arrows are **added directly** to the board (not shown as suggestions to accept); the user can delete them. A deleted suggested arrow is not suggested again (proposal).

## Data in
| Data | From | Why |
|---|---|---|
| Assets of the Book: title, text, key terms, format | [[Asset]] | to find related assets |
| Measurements | [[A01 Asset measurement]] | easier assets before harder ones |
| Arrows drawn by the user | whiteboard | never removed; they also guide layout |
| Order in the source file (headings, chapters) | [[A13 File to Book conversion]] | natural reading order |
| Current positions | whiteboard | Undo, and to move as little as needed |

## Data out
| Output | Used by |
|---|---|
| Suggested arrows with label and strength 0–1 | whiteboard, [[A12 Lecture pattern]], [[A06 Task understanding]] (neighbour assets) |
| New positions for every asset (+ the old ones for Undo) | whiteboard |
| Groups (clusters) of assets | whiteboard, [[A12 Lecture pattern]] (sections) |
| Layout quality numbers + confidence | [[A17 AI referee]] |
| Key terms and definitions (shared extractor) | [[A07 Question generation]] (blanks and answers), [[A21 Effort and luck checks]] (is the content about this Book?) |
| Asset arrows, prerequisite arrows | [[A19 Chat context retrieval]] (add the prerequisite asset), [[A08 Weak-point detection]] (review the prerequisite first) |

## Runs and storage
| | |
|---|---|
| **Runs when** | a new asset enters a Book; right after File → Book conversion; the user presses "Organize" |
| **Reads** | Asset, AssetLink (the user's own arrows), asset positions |
| **Writes (where the result lives)** | AssetLink rows marked `suggested` (kind + label), x/y positions on Asset, cluster id |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    B[Organize pressed] --> K[1 · Key terms per asset]
    K --> S[2 · Similarity between every pair]
    S --> E[3 · Suggest arrows + labels]
    E --> G[4 · Group into clusters]
    G --> Q{Mostly one-way order?}
    Q -- yes --> LY[5a · Layered layout, top to bottom]
    Q -- no --> FD[5b · Force-directed layout]
    LY --> M[6 · Measure layout quality]
    FD --> M
    M --> AI[A17 AI referee] --> AP[7 · Apply + keep Undo snapshot]
```
1. **Key terms** for each asset (YAKE-style extraction, reusing the existing `normalize()` so "Đệ quy" = "de quy").
2. **Similarity** of every pair: TF-IDF cosine of their texts + shared key terms + same source section.
3. **Suggest arrows** when similarity ≥ `EDGE_MIN`, plus rule-based labels:
   - *prerequisite*: a term defined in A ("X là …", "X is …") is used in B, A earlier than B; labels that define nothing ("Ví dụ:", "Nguyên lý 1:", "Syntax:", one short word) are not terms;
   - *example of*: B starts with "Ví dụ"/"Example" and shares terms with A;
   - *part of*: B was under A's heading in the source file; two parts of one section ("X", "X (2)") are not;
   - an asset that is only its title (a picture with no text read yet) gets at most one arrow, *part of* from the text it sat under, and joins no group;
   - *compare*: a comparison asset mentions both.
   User arrows are always kept and count as strength 1.
4. **Clusters**: groups of strongly connected assets (connected components above `CLUSTER_MIN`, or Louvain community detection when the Book is big).
5. **Layout**:
   - if the arrows form an almost one-way order (few cycles), use a **layered layout** (dagre/ELK style): prerequisites on top, harder assets lower, using [[A01 Asset measurement]] difficulty to break ties;
   - otherwise a **force-directed layout** (Fruchterman–Reingold): connected assets attract, all assets repel.
   Clusters are laid out as regions; pinned items (for example a lecture) stay where they are.
6. **Measure** the result: overlapping boxes, arrow crossings, total arrow length, how far assets moved.
7. **Apply** at once and keep the previous positions for **Undo**.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `EDGE_MIN` | 0.25 | similarity needed to suggest an arrow |
| `CLUSTER_MIN` | 0.4 | similarity to put two assets in one group |
| `MAX_SUGGESTED_EDGES_PER_ASSET` | 3 | avoid a "hairball" |
| `CYCLE_SHARE_FOR_LAYERED` | 0.1 | above this share of arrows in cycles, use force-directed |
| node spacing, layer spacing | 80 px, 120 px | layout spacing |

## Confidence score
- For each suggested arrow: its similarity and the gap to the next-best candidate.
- For the layout: `1 − normalized(crossings + overlaps)`; 1 = no crossings, no overlaps.

## AI check
AI gets asset titles, short summaries, the suggested arrows and the layout numbers; it may propose different arrows/labels and positions but **cannot edit content**. The referee keeps AI's version only when its layout numbers are better (fewer crossings/overlaps, no lost user arrows) and its new arrows pass the similarity floor ([[A17 AI referee]]).

## Connections
- Fed by: [[A01 Asset measurement]], [[A13 File to Book conversion]].
- Feeds: [[A12 Lecture pattern]], [[A06 Task understanding]], the graph view of the Book ([[Q4 Workplace]]), [[A07 Question generation]], [[A08 Weak-point detection]], [[A19 Chat context retrieval]], [[A21 Effort and luck checks]].

## Existing code
- None for layout (no whiteboard today). The UI library is still to be named by you ([[Open questions]]). If it is React Flow, it documents dagre, d3-force and ELK layouts.
- `src/retrieval/search.py` already does keyword coverage + cosine similarity, reusable for step 2.

## Benchmark & tests
- Layout: crossings, overlaps and time to compute on Books of 5, 20, 50, 100 assets.
- Arrows: on 10 hand-labelled Books, precision/recall of suggested arrows against arrows a student drew.
- Tests: user arrows never removed; Undo restores exactly; same input → same layout; no content field changes.

## Limitations
- Word overlap misses relationships expressed with different words.
- "Prerequisite" detection by definition patterns only works when definitions are written explicitly.
- Force-directed layouts can look different after small changes; keep movement small.

## What the research says
- React Flow's docs compare **dagre** (simple, fast, good for trees and flows), **d3-force** (force-directed, iterative) and **ELK** (most features, hardest to use) ([React Flow layouting guide](https://reactflow.dev/learn/layouting/layouting)).
- Layered layouts suit one-way graphs (workflows, trees); "hairball" graphs need force-directed layouts ([dev.to article](https://dev.to/ramy_othman/auto-layout-you-dont-have-to-build-1311), [ELK paper](https://arxiv.org/pdf/2311.00533)).
- TF-IDF vectors with cosine similarity are the usual choice for representing documents; BM25 is mainly a ranking function ([bag-of-words similarity study](https://arxiv.org/pdf/1902.03402)).
