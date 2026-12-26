# 0004. Retrieval relevance score = keyword coverage

Date: 2026-10-25 · Status: accepted · Decider: lead

## Context
CHT-01 must say "not from your files" when nothing relevant is found, which needs an absolute relevance
threshold. FTS5 BM25 values depend on corpus size (near zero for a small library), so a fixed BM25
threshold does not work.

## Decision
Order candidates by BM25; score each = share of the query's content words (stopwords removed, diacritics
folded) present in the chunk, 0..1. Threshold `RETRIEVAL_MIN_SCORE=0.25`. When embeddings are added, the
hybrid score is `0.5 * coverage + 0.5 * cosine` (docs/old-v1/architecture-old-v1.md#retrieval).

## Consequences
- Explainable in the defense ("3 of 4 query words appear on page 12") and stable across corpus sizes.
- Misses synonyms until embeddings land; measure with the retrieval benchmark before and after.
