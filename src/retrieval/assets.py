"""Search inside the student's assets (A19, v2 WP13).

Every asset is cut into passages (paragraphs, quiz items, cards) stored as chunks with
`asset_id`, in the same FTS5 index as file chunks (Postgres: the `search_vector` trigger). A
search keeps to the attached assets or Books, re-ranks the keyword candidates with MMR so the
passages cover different ideas, and adds the best passage of a prerequisite asset. Citations
point to the asset and, when it came from a file, to the file and page.
Spec: docs/v2/04 Algorithms/A19 Chat context retrieval.md.
"""

import json
import math
import re
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from src.books.access import visible_book_ids
from src.core import jobs
from src.db import _is_sqlite
from src.models.schemas import LinkKind, SearchHit
from src.models.tables import AssetLinkRow, AssetRow, BookRow, ChunkRow, UserRow
from src.retrieval.search import (
    CANDIDATE_FACTOR,
    SNIPPET_CHARS,
    _coverage,
    _fold,
    _terms,
    index_chunks,
    remove_chunks,
)

K = 6  # passages sent
MMR_LAMBDA = 0.7  # relevance against variety (answer sheet, 2026-12-10)
MIN_COVERAGE = 0.2  # below: "I could not find this in the attached Book"
PASSAGE_CHARS = 900  # a passage is about one paragraph
PREREQUISITE_SHARE = 0.9  # a prerequisite's passage ranks just below the one that needs it
INDEX_PER_RUN = 50  # assets indexed by one run of the backfill job
_WORD = re.compile(r"\w+")


# --- Passages ----------------------------------------------------------------------------------


def passages(content: dict, title: str) -> list[str]:
    """An asset's text cut into passages: paragraphs of a Text box, one quiz item, one card, one
    comparison panel; short pieces are joined up to PASSAGE_CHARS (A19 step 1)."""
    kind = content.get("format")
    if kind == "quiz":
        parts = [f"{i.get('question', '')} {i.get('answer', '')}" for i in content.get("items", [])]
    elif kind == "flashcard":
        parts = [f"{c.get('front', '')}: {c.get('back', '')}" for c in content.get("cards", [])]
    elif kind == "comparison":
        parts = [
            f"{p.get('title', '')}: {' '.join(p.get('details', []))}"
            for p in content.get("panels", [])
        ]
    elif kind == "image":
        parts = [content.get("ocr_text") or content.get("caption") or ""]
    elif kind == "video":
        parts = [content.get("transcript") or ""]
    elif kind == "links":
        parts = [f"{li.get('title', '')} {li.get('url', '')}" for li in content.get("links", [])]
    elif kind == "file":
        parts = [f"{content.get('filename', '')} {content.get('description', '')}".strip()]
    else:
        parts = re.split(r"\n\s*\n", content.get("markdown") or "")
    found: list[str] = []
    for part in (p.strip() for p in parts):
        if not part:
            continue
        while len(part) > PASSAGE_CHARS:
            cut = part.rfind(" ", 0, PASSAGE_CHARS)
            cut = cut if cut > PASSAGE_CHARS // 2 else PASSAGE_CHARS
            found.append(part[:cut].strip())
            part = part[cut:].strip()
        if found and len(found[-1]) + len(part) < PASSAGE_CHARS // 2:
            found[-1] = f"{found[-1]}\n{part}"
        elif part:
            found.append(part)
    return found or ([title] if title else [])


def _page(asset: AssetRow, n: int) -> int:
    pages = (asset.source or {}).get("pages") or []
    return int(pages[min(n, len(pages) - 1)]) if pages else 0


def index_asset(db: Session, asset: AssetRow) -> None:
    """Index the asset's passages again after a change; a trashed asset keeps its passages until
    it is purged, search skips it. Does not commit."""
    old = list(db.scalars(select(ChunkRow).where(ChunkRow.asset_id == asset.id)))
    if old:
        remove_chunks(db, old)
        db.execute(delete(ChunkRow).where(ChunkRow.asset_id == asset.id))
    rows = [
        ChunkRow(
            file_id=None,
            asset_id=asset.id,
            page=_page(asset, n),
            chunk_index=n,
            text=f"{asset.title}\n{passage}" if n == 0 else passage,
        )
        for n, passage in enumerate(passages(asset.content or {}, asset.title))
    ]
    db.add_all(rows)
    db.flush()
    index_chunks(db, rows)


@jobs.register("a19_index", every=timedelta(minutes=10))
def index_missing(db: Session, user: UserRow, now: datetime) -> None:
    """Assets saved before WP13 get their passages here, a few at a time."""
    has = select(ChunkRow.asset_id).where(ChunkRow.asset_id.is_not(None))
    rows = db.scalars(
        select(AssetRow)
        .where(AssetRow.user_id == user.id, AssetRow.deleted_at.is_(None), AssetRow.id.not_in(has))
        .limit(INDEX_PER_RUN)
    ).all()
    for row in rows:
        index_asset(db, row)
    if rows:
        db.commit()


# --- Search ------------------------------------------------------------------------------------


def _vector(passage: str) -> Counter[str]:
    return Counter(w for w in _WORD.findall(_fold(passage)) if len(w) > 2)


def _similar(a: Counter[str], b: Counter[str]) -> float:
    dot = sum(v * b[w] for w, v in a.items())
    norm = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return dot / norm if norm else 0.0


def mmr(hits: list[SearchHit], k: int = K, weight: float = MMR_LAMBDA) -> list[SearchHit]:
    """Maximal marginal relevance: each next passage is the one with the best
    `weight × score − (1 − weight) × likeness to the passages already chosen` (A19, MMR)."""
    left = list(hits)
    vectors = {id(h): _vector(h.snippet) for h in hits}
    chosen: list[SearchHit] = []
    while left and len(chosen) < k:

        def value(h: SearchHit) -> float:
            like = max((_similar(vectors[id(h)], vectors[id(c)]) for c in chosen), default=0)
            return weight * h.score - (1 - weight) * like

        best = max(left, key=lambda h: (value(h), -left.index(h)))
        chosen.append(best)
        left.remove(best)
    return chosen


def search_assets(
    db: Session,
    user_id: int,
    query: str,
    top_k: int = K,
    asset_ids: list[int] | None = None,
    book_ids: list[int] | None = None,
    course_id: int | None = None,
) -> list[SearchHit]:
    """Passages of the student's assets that answer a query, MMR-ranked (A19 steps 2–3). Only
    Books the student owns, never the trash."""
    terms = _terms(query)
    if not terms:
        return []
    scope = (
        "b.user_id = :user_id AND b.deleted_at IS NULL AND a.deleted_at IS NULL"
        " AND c.asset_id IS NOT NULL"
    )
    params: dict = {"user_id": user_id, "k": top_k * CANDIDATE_FACTOR * 2}
    if asset_ids:
        scope += " AND a.id IN (" + ",".join(str(int(i)) for i in asset_ids) + ")"
    if book_ids:
        scope += " AND a.book_id IN (" + ",".join(str(int(i)) for i in book_ids) + ")"
    if course_id is not None:
        scope += " AND b.course_id = :course_id"
        params["course_id"] = course_id
    columns = (
        "c.id AS chunk_id, c.page, c.text, a.id AS asset_id, a.title, a.book_id, a.source,"
        " b.course_id"
    )
    joins = "JOIN assets a ON a.id = c.asset_id JOIN books b ON b.id = a.book_id"
    if _is_sqlite:
        params["match"] = " OR ".join(f'"{t}"' for t in terms)
        sql = (
            f"SELECT {columns} FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid {joins} "
            f"WHERE chunks_fts MATCH :match AND {scope} ORDER BY bm25(chunks_fts), c.id LIMIT :k"
        )
    else:
        params["match"] = " OR ".join(terms)
        tsq = "websearch_to_tsquery('simple', :match)"
        sql = (
            f"SELECT {columns} FROM chunks c {joins} WHERE c.search_vector @@ {tsq} AND {scope} "
            f"ORDER BY ts_rank_cd(c.search_vector, {tsq}) DESC, c.id LIMIT :k"
        )
    hits = []
    for r in db.execute(text(sql), params).mappings():
        source = r["source"]
        if isinstance(source, str):
            source = json.loads(source)
        source = source or {}
        hits.append(
            SearchHit(
                file_id=source.get("file_id"),
                file_name=r["title"],
                page=r["page"],
                chunk_id=r["chunk_id"],
                score=_coverage(terms, r["text"]),
                snippet=r["text"][:SNIPPET_CHARS],
                asset_id=r["asset_id"],
                book_id=r["book_id"],
                course_id=r["course_id"],
            )
        )
    hits.sort(key=lambda h: (-h.score, h.chunk_id))
    return mmr(hits, top_k)


def context_for(
    db: Session,
    user: UserRow,
    question: str,
    asset_ids: list[int] | None = None,
    book_ids: list[int] | None = None,
    top_k: int = K,
) -> tuple[list[SearchHit], float]:
    """What to give AI for a question about attached assets or Books: the MMR passages plus the
    best passage of a prerequisite of a chosen asset (A19 step 4), and the confidence (best
    score). Below MIN_COVERAGE nothing is returned: "not found in this Book"."""
    hits = search_assets(db, user.id, question, top_k, asset_ids, book_ids)
    confidence = max((h.score for h in hits), default=0.0)
    if confidence < MIN_COVERAGE:
        return [], confidence
    chosen = {h.asset_id for h in hits}
    needs = db.scalars(
        select(AssetLinkRow.from_asset_id).where(
            AssetLinkRow.to_asset_id.in_(chosen),
            AssetLinkRow.kind == LinkKind.prerequisite.value,
            AssetLinkRow.from_asset_id.not_in(chosen),
        )
    ).all()
    for asset_id in dict.fromkeys(needs):
        extra = search_assets(db, user.id, question, 1, [asset_id]) or _first(db, user, asset_id)
        for hit in extra[:1]:
            best = next(h for h in hits if h.asset_id is not None)
            hits.append(hit.model_copy(update={"score": round(best.score * PREREQUISITE_SHARE, 4)}))
    return hits, round(confidence, 4)


def _first(db: Session, user: UserRow, asset_id: int) -> list[SearchHit]:
    """The opening passage of an asset, when no word of the question is in it."""
    row = db.execute(
        select(ChunkRow, AssetRow, BookRow)
        .join(AssetRow, AssetRow.id == ChunkRow.asset_id)
        .join(BookRow, BookRow.id == AssetRow.book_id)
        .where(
            ChunkRow.asset_id == asset_id,
            BookRow.id.in_(visible_book_ids(user)),
            AssetRow.deleted_at.is_(None),
        )
        .order_by(ChunkRow.chunk_index)
        .limit(1)
    ).first()
    if row is None:
        return []
    chunk, asset, book = row
    return [
        SearchHit(
            file_id=(asset.source or {}).get("file_id"),
            file_name=asset.title,
            page=chunk.page,
            chunk_id=chunk.id,
            score=0.0,
            snippet=chunk.text[:SNIPPET_CHARS],
            asset_id=asset.id,
            book_id=book.id,
            course_id=book.course_id,
        )
    ]
