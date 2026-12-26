"""Search index over file chunks (LIB-02, LIB-06, CHT-01). Owner: member 3.

Keyword search uses SQLite FTS5 (BM25, diacritics-insensitive). When the AI provider gives
embeddings, the keyword candidates are re-ranked by a hybrid score (keyword coverage + cosine
similarity); with the offline stub, ranking is keyword-only.
See docs/old-v1/architecture-old-v1.md#retrieval.
"""

import json
import math
import re
import unicodedata

from sqlalchemy import text
from sqlalchemy.orm import Session

from src.ai.llm import LLMError, get_llm
from src.db import _is_sqlite
from src.models.schemas import SearchHit
from src.models.tables import ChunkRow

_WORD = re.compile(r"\w+", re.UNICODE)
SNIPPET_CHARS = 300
CANDIDATE_FACTOR = 3  # keyword candidates fetched per result before hybrid re-ranking
KEYWORD_WEIGHT = 0.5  # hybrid score = 0.5 * coverage + 0.5 * cosine
STOPWORDS = set(
    # en
    "the a an is are of in on to and or what how why does do my me about say says for with "
    "this that it explain lecture notes slides file files "
    # vi, written without diacritics because _terms folds them away
    "la gi cua va trong theo nhu nao cho minh toi ve giai thich tai lieu bai giang".split()
)


def index_chunks(db: Session, chunks: list[ChunkRow]) -> None:
    """Add saved chunks to the FTS index (LIB-02). Call after db.flush() so ids exist."""
    if not _is_sqlite:
        return  # Postgres: search_vector is maintained by a trigger
    for chunk in chunks:
        db.execute(
            text("INSERT INTO chunks_fts(rowid, text) VALUES (:id, :text)"),
            {"id": chunk.id, "text": chunk.text},
        )


def remove_chunks(db: Session, chunks: list[ChunkRow]) -> None:
    """Remove chunks from the FTS index; call before deleting the rows (LIB-07)."""
    if not _is_sqlite:
        return  # Postgres: row deletion is enough; no external FTS table
    for chunk in chunks:
        db.execute(
            text("INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', :id, :text)"),
            {"id": chunk.id, "text": chunk.text},
        )


def _fold(text: str) -> str:
    """Lowercase and strip Vietnamese diacritics, like the FTS5 tokenizer does."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _terms(text: str) -> list[str]:
    """Content words of a query: folded, no stopwords, no 1-letter words, max 12."""
    raw = [w for w in _WORD.findall(text) if len(w) > 1]
    expanded: list[str] = []
    # Split snake_case / camelCase code identifiers into sub-words.
    for token in raw:
        folded = _fold(token)
        if folded not in STOPWORDS:
            expanded.append(folded)
        camel_split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", token)
        for part in camel_split.split("_"):
            p = _fold(part)
            if len(p) > 1 and p not in STOPWORDS:
                expanded.append(p)
    return list(dict.fromkeys(expanded))[:12]


def _coverage(terms: list[str], chunk_text: str) -> float:
    """Relevance score 0..1 = share of query terms found in the chunk (explainable, R3)."""
    if not terms:
        return 0.0
    words: set[str] = set()
    # Include identifier sub-tokens for code search coverage.
    for token in _WORD.findall(chunk_text):
        words.add(_fold(token))
        for part in re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", token).split("_"):
            if len(part) > 1:
                words.add(_fold(part))
    return round(sum(1 for t in terms if t in words) / len(terms), 4)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return max(dot / norm, 0.0) if norm else 0.0


def _query_vector(query: str) -> list[float] | None:
    try:
        vectors = get_llm().embed([query])
    except LLMError:
        return None
    return vectors[0] if vectors else None


def search(
    db: Session,
    user_id: int,
    query: str,
    top_k: int = 6,
    file_ids: list[int] | None = None,
    course_id: int | None = None,
    file_type: str | None = None,
    tag: str | None = None,
) -> list[SearchHit]:
    """Rank chunks of the user's ready files for a query (LIB-06).

    Candidates: FTS5 BM25 keyword matches, plus meaning matches by embedding similarity when the
    provider gives embeddings (this also finds passages written in another language). Score:
    keyword coverage (see _coverage), blended with cosine similarity when available; callers
    compare it with RETRIEVAL_MIN_SCORE to decide "nothing relevant found".
    """
    terms = _terms(query)
    scope = " f.status = 'ready' AND f.user_id = :user_id"
    params: dict = {"user_id": user_id, "k": top_k * CANDIDATE_FACTOR}
    if file_ids:
        scope += " AND c.file_id IN (" + ",".join(str(int(i)) for i in file_ids) + ")"
    if course_id is not None:
        scope += " AND f.course_id = :course_id"
        params["course_id"] = course_id
    if file_type:
        scope += " AND f.file_type = :file_type"
        params["file_type"] = file_type
    if tag:
        if _is_sqlite:
            scope += " AND EXISTS (SELECT 1 FROM json_each(f.tags) WHERE json_each.value = :tag)"
            params["tag"] = tag
        else:
            scope += " AND f.tags::jsonb @> cast(:tag_json as jsonb)"
            params["tag_json"] = json.dumps([tag])
    columns = (
        "c.id AS chunk_id, c.file_id, c.page, c.text, c.embedding, f.name AS file_name, f.course_id"
    )
    rows: list = []
    if terms:
        if _is_sqlite:
            params["match"] = " OR ".join(f'"{t}"' for t in terms)
            sql = (
                f"SELECT {columns} FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid "
                f"JOIN files f ON f.id = c.file_id WHERE chunks_fts MATCH :match AND {scope} "
                "ORDER BY bm25(chunks_fts), c.id LIMIT :k"
            )
        else:
            params["match"] = " OR ".join(terms) 
            tsq = "websearch_to_tsquery('simple', :match)"
            sql = (
                f"SELECT {columns} FROM chunks c "
                f"JOIN files f ON f.id = c.file_id "
                f"WHERE c.search_vector @@ {tsq} AND {scope} "
                f"ORDER BY ts_rank_cd(c.search_vector, {tsq}) DESC, c.id LIMIT :k"
            )
        rows = list(db.execute(text(sql), params).mappings().all())

    embedded = (
        f"FROM chunks c JOIN files f ON f.id = c.file_id WHERE c.embedding IS NOT NULL AND {scope}"
    )
    qvec = None
    if db.execute(text(f"SELECT 1 {embedded} LIMIT 1"), params).first():
        qvec = _query_vector(query)
    vectors: dict[int, list[float]] = {}
    if qvec:
        ranked = []
        for r in db.execute(text(f"SELECT {columns} {embedded}"), params).mappings():
            vector = (
                json.loads(r["embedding"]) if isinstance(r["embedding"], str) else r["embedding"]
            )
            vectors[r["chunk_id"]] = vector
            ranked.append((_cosine(qvec, vector), r))
        ranked.sort(key=lambda x: (-x[0], x[1]["chunk_id"]))
        seen = {r["chunk_id"] for r in rows}
        rows += [r for _, r in ranked[: params["k"]] if r["chunk_id"] not in seen]

    hits = []
    for r in rows:
        score = _coverage(terms, r["text"])
        vector = vectors.get(r["chunk_id"])
        if qvec and vector:
            score = round(KEYWORD_WEIGHT * score + (1 - KEYWORD_WEIGHT) * _cosine(qvec, vector), 4)
        hits.append(
            SearchHit(
                file_id=r["file_id"],
                file_name=r["file_name"],
                page=r["page"],
                chunk_id=r["chunk_id"],
                score=score,
                snippet=r["text"][:SNIPPET_CHARS],
                course_id=r["course_id"],
            )
        )
    if qvec:
        hits.sort(key=lambda h: -h.score)  # stable: ties keep the keyword order
    return hits[:top_k]
