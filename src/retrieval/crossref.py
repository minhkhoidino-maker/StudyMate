"""Smart cross-referencing from exam questions to lecture pages (EXM-21, LIB-06). Owner: member 3.

Finds the most relevant study-file pages for a seen exam question without requiring an external
vector database: anchors on the question's original source chunk when still available, then
enriches or recovers using StudyMate's hybrid retrieval (SQLite FTS5 + embedding cosine similarity),
prioritizing files in the same course and deduplicating by (file_id, page).
"""

from collections.abc import Callable

from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.models.schemas import FileStatus, SearchHit, Source
from src.models.tables import ChunkRow, StoredFileRow
from src.retrieval.search import SNIPPET_CHARS, search

_TRIVIAL_ANSWERS = {"true", "false"}


def build_reference_query(
    question_text: str,
    answer_text: str = "",
    topic: str = "",
    explanation: str = "",
) -> str:
    """Build a search query from a question's topic, answer, stem and explanation (EXM-21)."""
    clean_answer = answer_text.split("|")[0].strip()
    if clean_answer.lower() in _TRIVIAL_ANSWERS:
        clean_answer = ""
    clean_question = question_text.replace("___", " ").strip()
    raw_parts = (topic, clean_answer, clean_question, explanation)
    parts = [p.strip() for p in raw_parts if p and p.strip()]
    return " ".join(parts)


def _snippet_for(
    chunk_text: str,
    question_text: str,
    answer_text: str,
    snippet_fn: Callable[[str, str, str], str] | None,
) -> str:
    if snippet_fn is not None:
        return snippet_fn(chunk_text, question_text, answer_text)
    return chunk_text.strip()[:SNIPPET_CHARS]


def find_question_references(
    db: Session,
    user_id: int,
    question_text: str,
    answer_text: str = "",
    *,
    topic: str = "",
    explanation: str = "",
    course_id: int | None = None,
    primary_chunk: ChunkRow | None = None,
    primary_file: StoredFileRow | None = None,
    snippet_fn: Callable[[str, str, str], str] | None = None,
    limit: int = 3,
    min_score: float | None = None,
) -> list[Source]:
    """Return up to `limit` lecture-page references for an exam question (EXM-21, LIB-06).

    1. Anchors on `primary_chunk` (if its file is still ready) with score 1.0.
    2. Searches the user's ready library files via hybrid retrieval, prioritizing `course_id`
       before falling back to the full library.
    3. Filters out hits below `min_score` (default `RETRIEVAL_MIN_SCORE`) and deduplicates by
       `(file_id, page)` so each lecture page appears at most once.
    """
    if limit <= 0:
        return []

    threshold = get_settings().RETRIEVAL_MIN_SCORE if min_score is None else min_score
    clean_answer = answer_text.split("|")[0].strip()
    if clean_answer.lower() in _TRIVIAL_ANSWERS:
        clean_answer = ""

    results: list[Source] = []
    seen_pages: set[tuple[int, int]] = set()

    if (
        primary_chunk is not None
        and primary_file is not None
        and primary_file.status == FileStatus.ready.value
    ):
        results.append(
            Source(
                file_id=primary_file.id,
                file_name=primary_file.name,
                page=primary_chunk.page,
                chunk_id=primary_chunk.id,
                score=1.0,
                snippet=_snippet_for(primary_chunk.text, question_text, clean_answer, snippet_fn),
            )
        )
        seen_pages.add((primary_file.id, primary_chunk.page))

    if len(results) >= limit:
        return results[:limit]

    query = build_reference_query(
        question_text=question_text,
        answer_text=clean_answer,
        topic=topic,
        explanation=explanation,
    )
    if not query:
        return results

    candidates: list[SearchHit] = []
    fetch_k = max(limit * 8, 24)
    if course_id is not None:
        candidates.extend(search(db, user_id, query, top_k=fetch_k, course_id=course_id))
    if len(candidates) < fetch_k:
        candidates.extend(search(db, user_id, query, top_k=fetch_k))

    for hit in candidates:
        if len(results) >= limit:
            break
        if hit.score < threshold:
            continue
        page_key = (hit.file_id, hit.page)
        if page_key in seen_pages:
            continue
        seen_pages.add(page_key)
        chunk = db.get(ChunkRow, hit.chunk_id)
        raw_text = chunk.text if chunk is not None else hit.snippet
        results.append(
            Source(
                file_id=hit.file_id,
                file_name=hit.file_name,
                page=hit.page,
                chunk_id=hit.chunk_id,
                score=hit.score,
                snippet=_snippet_for(raw_text, question_text, clean_answer, snippet_fn),
            )
        )

    return results
