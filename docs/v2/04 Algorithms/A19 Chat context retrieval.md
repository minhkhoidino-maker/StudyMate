---
tags: [algorithm, Q2]
id: A19
status: approved
---
# A19 Chat context retrieval (attached asset or Book)

> [!abstract] In one sentence
> When the user attaches an asset or a whole Book to a chat question, pick the passages that actually answer the question (search inside the attachment) and give only those to the AI, with citations back to the asset.

Feature description: [[Chat module]]. *Added by Claude as a missing piece: a whole Book can be too big to send to AI, so something must choose the relevant parts.*

## Decided by the lead
- The user can **attach an asset or a Book** to a chat message to **ask about a method** written inside it ([[Chat module]]).
- Chat keeps citing the user's files, which now live inside Books ([[Q1 Information]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> **MMR** (maximal marginal relevance) re-ranks the BM25 results so the passages cover **different ideas** instead of repeating one (start λ = 0.7, tuned by the benchmark).

## Data in
| Data | From | Why |
|---|---|---|
| Question text | chat | what to look for |
| Attached asset(s) / Book | [[Asset]], [[Book]] | where to look |
| Asset arrows | [[A02 Organize and connect]] | include a prerequisite asset when the answer depends on it |
| Study question + the page and selection the user is on | [[A20 Butler commands]] | what to search |

## Data out
| Output | Used by |
|---|---|
| Top passages with asset id and position | chat answer (AI), source chips |
| Confidence | [[A17 AI referee]] / chat ("not found in this Book" when low) |

## Runs and storage
| | |
|---|---|
| **Runs when** | each butler question with an attached asset or Book, or asked from a Book page |
| **Reads** | Asset text, the FTS index, AssetLink |
| **Writes (where the result lives)** | nothing new: passages and citations go into the Message's `sources` |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
1. Split attached assets into passages (paragraphs, quiz items, cards).
2. Keyword search (existing SQLite FTS5 BM25, diacritics-insensitive) inside the attachment only.
3. Re-rank with the existing hybrid score (0.5 keyword coverage + 0.5 embedding cosine when embeddings exist).
4. Add the linked prerequisite asset's best passage when a "prerequisite" arrow points to the chosen asset.
5. Send the top `K` passages to AI with their ids; the answer cites them.

## Parameters
| Name | Start | Meaning |
|---|---|---|
| `K` | 6 | passages sent |
| `KEYWORD_WEIGHT` | 0.5 (existing) | hybrid weight |
| `MIN_COVERAGE` | 0.2 | below → "I could not find this in the attached Book" |

## Confidence score
Best passage's hybrid score.

## AI check
The chat answer is AI's by nature; the existing answer checks (`src/safeguards/answer_quality.py`, source tagging) stay. Retrieval itself is checked by whether the answer's citations point to the retrieved passages.

## Connections
- Fed by: [[A02 Organize and connect]], [[A13 File to Book conversion]], [[A20 Butler commands]].
- Feeds: [[Chat module]], [[Lecture]] (when started from chat).

## Existing code
`src/retrieval/search.py` (FTS5 + hybrid), `src/retrieval/crossref.py`, `src/chat/`, `frontend/src/pages/chat/SourceChips.tsx`.

## Benchmark & tests
- 50 questions about attached Books: recall@K of the passage containing the answer.

## Limitations
- Questions phrased very differently from the text depend on embeddings being available.
