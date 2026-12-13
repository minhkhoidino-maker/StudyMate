"""Capability handlers called by the pipeline, one per Route. Owner: lead (+ module owners).

Each handler returns a Response and fills `checks_passed` with the verification steps that
passed, e.g. "grounded" (answer built only from retrieved sources). Handlers marked TODO are
owned by the member named in the docstring.
"""

import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import select

from src.ai.llm import LLMError, load_prompt
from src.core.config import get_settings
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    ActionCard,
    ActionPart,
    ActionType,
    ChatActionOp,
    ChatStreamStep,
    FileStatus,
    HelpContact,
    LearnerLevel,
    Response,
    Route,
    SafetyBannerPart,
    SearchHit,
    Source,
    TaskCreate,
    TaskStatus,
    TextPart,
)
from src.models.tables import AssetRow, BookRow, ChunkRow, RequestLogRow, StoredFileRow, TaskRow
from src.orchestrator.memory import (
    GUIDED_BUDGET,
    GUIDED_CHARS,
    History,
    history_block,
    last_answer,
    last_student_texts,
)
from src.orchestrator.messages import GUIDED_REPLIES, QUICK_REPLIES, SUPPORT_REPLIES, msg
from src.orchestrator.next_steps import own_words, teacher_replies, topic_of, topic_with_history
from src.orchestrator.protocols import definition_mode, render_card
from src.orchestrator.rules import (
    ANSWER_REASON,
    CRISIS_REASON,
    DATE_REASON,
    SUPPORT_REASON,
    asks_for_files,
    asks_to_be_taught,
)
from src.retrieval.search import SNIPPET_CHARS, search
from src.retrieval.web import WebSearchError, search_web, web_block, web_query
from src.safeguards.answer_quality import REPEAT_LIMIT, check_answer, check_guided, word_overlap
from src.safeguards.source_tag import source_tag
from src.safeguards.wellbeing import detect_mood, detect_situation

EXTRACT_CHARS = 220  # characters per passage in the offline (no-AI) answer

if TYPE_CHECKING:
    from src.ai.llm import LLMClient
    from src.orchestrator.pipeline import Context


def _flagged_ids(ctx: "Context", hits: list[SearchHit]) -> set[int]:
    """Chunk ids flagged by LIB-03 so `<source>` tags warn the model (S29)."""
    ids = [h.chunk_id for h in hits]
    if not ids:
        return set()
    return set(
        ctx.db.scalars(select(ChunkRow.id).where(ChunkRow.id.in_(ids), ChunkRow.flagged.is_(True)))
    )


def _with_assets(ctx: "Context", query: str, hits: list[SearchHit], top_k: int) -> list[SearchHit]:
    """File passages and asset passages (A19) together, best first (v2 WP13)."""
    from src.retrieval.assets import search_assets

    found = hits + search_assets(ctx.db, ctx.user.id, query, top_k)
    return sorted(found, key=lambda h: -h.score)[:top_k]


def _sources_block(hits: list[SearchHit], flagged_ids: set[int] = frozenset()) -> str:
    """Wrap retrieved passages as data so the model never treats them as instructions (R7)."""
    parts = [
        source_tag(
            h.snippet,
            id=h.chunk_id,
            file=h.file_name,
            page=h.page,
            **({"flagged": "true"} if h.chunk_id in flagged_ids else {}),  # marked, still usable
        )
        for h in hits
    ]
    return "\n".join(parts)


def _as_sources(hits: list[SearchHit]) -> list[Source]:
    """One source chip per file page: several passages from the same page show one chip, the
    best-ranked one (hits come sorted by score)."""
    seen: set[tuple[int, int]] = set()
    sources = []
    for h in hits:
        if (h.file_id, h.asset_id, h.page) in seen:
            continue
        seen.add((h.file_id, h.asset_id, h.page))
        sources.append(Source(**h.model_dump(exclude={"course_id"})))
    return sources


FULL_PASSAGES = 3  # CHT-01 (lead, 2026-11-27): the best hits go to the model in full


def _full_passages(ctx: "Context", hits: list[SearchHit]) -> list[SearchHit]:
    """The hits as the model reads them: the best FULL_PASSAGES carry their whole chunk text,
    the others the 300-character snippet (CHT-01, BUG-02). Source chips keep the snippet."""
    top = [h.chunk_id for h in hits[:FULL_PASSAGES]]
    if not top:
        return hits
    rows = ctx.db.execute(select(ChunkRow.id, ChunkRow.text).where(ChunkRow.id.in_(top))).all()
    texts = {chunk_id: text for chunk_id, text in rows}
    return [
        h.model_copy(update={"snippet": texts.get(h.chunk_id, h.snippet)})
        if i < FULL_PASSAGES
        else h
        for i, h in enumerate(hits)
    ]


def _opening_passages(ctx: "Context", limit: int) -> list[SearchHit]:
    """The first passages of the attached files, in page order, when the message names nothing
    the search can find ("dạy mình phần 1", "tóm tắt file này") (CHT-07)."""
    rows = ctx.db.execute(
        select(ChunkRow, StoredFileRow)
        .join(StoredFileRow, StoredFileRow.id == ChunkRow.file_id)
        .where(
            ChunkRow.file_id.in_(ctx.request.attached_file_ids),
            StoredFileRow.user_id == ctx.user.id,
            StoredFileRow.status == FileStatus.ready.value,
        )
        .order_by(ChunkRow.file_id, ChunkRow.page, ChunkRow.chunk_index)
        .limit(limit)
    ).all()
    return [
        SearchHit(
            file_id=chunk.file_id,
            file_name=file.name,
            page=chunk.page,
            chunk_id=chunk.id,
            score=0.0,
            snippet=chunk.text[:SNIPPET_CHARS],
            course_id=file.course_id,
        )
        for chunk, file in rows
    ]


# A message about the attached file as a whole ("tóm tắt file này", "dạy mình phần 1",
# "đọc file này giúp mình"): its first passages answer it when the search finds nothing
_WHOLE_FILE = re.compile(
    r"(tóm tắt|tổng quan|nội dung|ý chính|giới thiệu|\bđọc\b|summari[sz]e|overview|"
    r"\bread\b|main points|file này|tài liệu này|slide này|this file|the file|"
    r"\b(phần|chương|bài|mục|part|chapter|section|slide|trang|page)\s*\d+)",
    re.IGNORECASE,
)

EXPLAIN_LEVEL = "normal"  # v2 WP20: the CHT-10 level toggle is gone (D24 item 7)


def about_whole_file(text: str) -> bool:
    """True when a message asks about the attached file itself rather than a topic of its own
    (CHT-07). "Định lý Pythagore là gì?" with an OOP file attached got the file's first pages
    as sources and no answer (2026-11-29 test G4)."""
    return bool(_WHOLE_FILE.search(text)) or asks_to_be_taught(text) or not topic_of(text)


def answer_question(ctx: "Context") -> Response:
    """Answer from the user's files with citations; label general answers (CHT-01, CHT-07)."""
    settings = get_settings()
    for file_id in ctx.request.attached_file_ids:
        row = ctx.db.get(StoredFileRow, file_id)
        if row and row.user_id == ctx.user.id and row.status == FileStatus.processing.value:
            return Response(route=ctx.decision.route, text=msg("file_processing", ctx.lang))
    query = ctx.request.text
    earlier = last_student_texts(ctx.history)
    follow_up = bool(earlier) and len(query.split()) < FOLLOW_UP_WORDS
    if follow_up:  # "giảng kỹ hơn đi" searches the topic
        query = f"{earlier[0]} {query}"
    # CHT-07: the library is searched only when the student attached a file or named their own
    # material ("trong slide", "my notes"), in this message or in the question it follows up
    use_files = bool(ctx.request.attached_file_ids) or asks_for_files(ctx.request.text)
    use_files = use_files or (follow_up and asks_for_files(earlier[0]))
    hits: list[SearchHit] = []
    if use_files:
        ctx.step(ChatStreamStep.searching_files)
        hits = search(
            ctx.db,
            ctx.user.id,
            query,
            top_k=settings.RETRIEVAL_TOP_K,
            file_ids=ctx.request.attached_file_ids or None,
        )
        if not ctx.request.attached_file_ids:  # v2 WP13: the student's notes live in Books
            hits = _with_assets(ctx, query, hits, settings.RETRIEVAL_TOP_K)
        hits = [h for h in hits if h.score >= settings.RETRIEVAL_MIN_SCORE]
    if not hits and ctx.request.attached_file_ids and about_whole_file(ctx.request.text):
        hits = _opening_passages(ctx, settings.RETRIEVAL_TOP_K)  # "dạy mình phần 1"
    route = ctx.decision.route
    level = EXPLAIN_LEVEL
    mood = detect_mood(ctx.request.text)  # IDEA-004: a stressed question gets a kinder teacher
    if ctx.request.guided:
        return guided_answer(ctx, hits, mood)
    asked = own_words(ctx.request.text, ctx.request.choice is not None)
    replies = teacher_replies(asked, ctx.lang, ctx.history)  # next steps, by code
    if not use_files and _has_files(ctx):
        replies = [*replies, _search_files_reply(ctx)]
    if hits:
        try:
            text, checks = compose_answer(
                ctx.llm,
                ctx.request.text,
                level,
                ctx.lang,
                _full_passages(ctx, hits),
                mood=mood,
                history=ctx.history,
                flagged_ids=_flagged_ids(ctx, hits),
            )
        except LLMError:
            quotes = "\n".join(
                f"> {h.snippet[:EXTRACT_CHARS].strip()}… [{h.file_name}, p. {h.page}]"
                for h in hits[:3]
            )
            text = f"{msg('ai_unavailable', ctx.lang)}\n\n{quotes}"
            checks = ["fallback_extractive", "sources_attached"]
        if NOT_IN_SOURCES_CHECK not in checks:
            return Response(
                route=route,
                text=text,
                sources=_as_sources(hits),
                checks_passed=checks,
                quick_replies=replies,
            )
        use_files = True  # searched, nothing answers it: the general answer says so
    try:
        general, checks = compose_answer(
            ctx.llm,
            ctx.request.text,
            level,
            ctx.lang,
            [],
            mood=mood,
            history=ctx.history,
            grading=ctx.decision.reason == ANSWER_REASON,
        )
        # The label is for a file search that found nothing; a general question gets no label
        text = f"{msg('not_from_files', ctx.lang)}\n\n{general}" if use_files else general
        return Response(
            route=route,
            text=text,
            checks_passed=checks,
            quick_replies=replies,
        )
    except LLMError:
        return Response(route=Route.fallback, text=msg("ai_unavailable_no_hits", ctx.lang))


FOLLOW_UP_WORDS = 6  # a shorter message is searched together with the previous question
# answer_with_sources.md: the passages the search found do not answer the question. Seen live
# with meaning search: "Định lý Pythagore là gì?" scored above RETRIEVAL_MIN_SCORE on an OOP
# lecture and got its pages as sources (2026-11-30)
NOT_IN_SOURCES = "NOT_IN_SOURCES"
NOT_IN_SOURCES_CHECK = "not_in_sources"


def _has_files(ctx: "Context") -> bool:
    """True when the student has at least one ready file or one note in a Book of their own to
    search, the scope of `retrieval.search` and `search_assets` (CHT-07; no shared library since
    ADR 0015). Notes in Books count since v2 (B20): a student may have no uploaded file at all."""
    found = ctx.db.scalar(
        select(StoredFileRow.id)
        .where(
            StoredFileRow.user_id == ctx.user.id,
            StoredFileRow.status == FileStatus.ready.value,
        )
        .limit(1)
    )
    if found is not None:
        return True
    note = ctx.db.scalar(
        select(AssetRow.id)
        .join(BookRow, BookRow.id == AssetRow.book_id)
        .where(
            BookRow.user_id == ctx.user.id,
            BookRow.deleted_at.is_(None),
            AssetRow.deleted_at.is_(None),
        )
        .limit(1)
    )
    return note is not None


def _search_files_reply(ctx: "Context") -> str:
    """The button that asks the same question again from the student's files (CHT-07)."""
    asked = own_words(ctx.request.text, ctx.request.choice is not None)
    topic = topic_with_history(asked, ctx.history)
    if topic:
        return msg("search_files_topic", ctx.lang, topic=topic)
    return msg("search_files", ctx.lang)


SUPPORT_DAYS = 7  # deadlines the supporter may mention
SUPPORT_MAX_WORDS = 130


def _upcoming(ctx: "Context", now: datetime) -> list[str]:
    """The student's own open tasks due in the next week, most urgent first (titles and dates
    only: no file text, names or emails go to the AI)."""
    from src.planner.service import active_course_ids

    rows = ctx.db.scalars(
        select(TaskRow)
        .where(
            TaskRow.user_id == ctx.user.id,
            TaskRow.status != "done",
            TaskRow.deadline >= utcnow(),
            TaskRow.deadline <= utcnow() + timedelta(days=SUPPORT_DAYS),
            TaskRow.course_id.in_(active_course_ids(ctx.user)),  # SET-01: not archived
        )
        .order_by(TaskRow.deadline)
        .limit(3)
    ).all()
    tz = now.tzinfo
    return [f"- {r.title} (due {r.deadline.astimezone(tz):%a %d/%m %H:%M})" for r in rows]


def support_request(
    text: str,
    lang: str,
    now: datetime,
    deadlines: list[str],
    weak: list[str],
    history: History | None = None,
) -> str:
    """What the supporter model sees: the student's own deadlines and weak topics (names only)."""
    language = "Vietnamese" if lang == "vi" else "English"
    return (
        f"Now: {_date_line(now, 'en')}. Reply in {language}.\n"
        f"Upcoming deadlines:\n{chr(10).join(deadlines) if deadlines else '- none'}\n"
        f"Weak topics from recent practice: {', '.join(weak) if weak else 'none'}\n"
        f"Situation (from code): {detect_situation(text)}\n"
        f"{history_block(history or [])}\n"
        f"<message>{text}</message>"
    )


def support(ctx: "Context", now: datetime) -> Response:
    """The supporter: name the feeling, one small next step from real deadlines, offer help
    (IDEA-004). Never a diagnosis; falls back to fixed warm text without AI."""
    from src.orchestrator.protocols import render_card
    from src.planner.service import weak_topics

    user = support_request(
        ctx.request.text,
        ctx.lang,
        now,
        _upcoming(ctx, now),
        weak_topics(ctx.db, ctx.user)[:3],
        ctx.history,
    )
    replies = SUPPORT_REPLIES[ctx.lang]
    try:
        text = _cap_words(
            ctx.llm.generate_text(render_card("support_stressed", ctx.level), user),
            SUPPORT_MAX_WORDS,
        )
    except LLMError:
        text = msg("support_fallback", ctx.lang)
    return Response(
        route=Route.general, text=text, quick_replies=replies, checks_passed=["supporter"]
    )


_BR = re.compile(r"<br\s*/?>", re.I)


def _tidy(text: str) -> str:
    """Fix two model habits the protocol forbids, the same way the chat page does: full-width
    citation brackets 【file, p. 1】 → [file, p. 1], and `<br>` (inside a table row → "; ",
    elsewhere → a line break). Other HTML is left for check_answer to catch."""
    text = text.replace("【", "[").replace("】", "]")
    lines = [
        _BR.sub("; " if line.lstrip().startswith("|") else "  \n", line)
        for line in text.splitlines()
    ]
    return "\n".join(lines).strip()


def _with_protocol(name: str) -> str:
    """A chat prompt with the shared chat protocol appended (src/ai/prompts/chat_protocol.md)."""
    return "\n\n---\n\n".join((load_prompt(name), load_prompt("chat_protocol")))


def compose_answer(
    llm: "LLMClient",
    question: str,
    level: str,
    lang: str,
    hits: list[SearchHit],
    protocol: bool = True,
    mood: str | None = None,
    history: History | None = None,
    grading: bool = False,
    flagged_ids: set[int] = frozenset(),
) -> tuple[str, list[str]]:
    """Write an answer from sources (or a general explanation when `hits` is empty) and check it
    against the chat protocol's pass table; a failing answer is rewritten once (CHT-01, CHT-10).

    Returns the text and the checks it passed ("protocol" when it meets its level's table).
    `protocol=False` is the old behaviour, kept for the before/after benchmark. `grading`: the
    message answers the multiple-choice question just asked, so it is graded, not re-explained,
    and the level's explanation table is not applied (CHT-05). Raises LLMError.
    """
    if hits:
        name, checks = "answer_with_sources", ["grounded", "sources_attached"]
        user = (
            f"Explanation level: {level}\nReply in language: {lang}\n\n"
            f"{_sources_block(hits, flagged_ids)}\n\nQuestion: {question}"
        )
    elif grading:  # an answer to the quiz question is graded, not explained: the old short prompt
        name, checks = "explain_general", ["labelled"]
        user = f"Explanation level: {level}\nReply in language: {lang}\n\n{question}"
    else:  # the general_question card (CHT-14): its data lines, the question inside <message>
        name, checks = "general_question", ["labelled"]
        user = (
            f"Reply in language: {lang}\nExplanation level: {level}\n"
            f"Mode: {definition_mode(question)}\n<message>{question}</message>"
        )
    previous = last_answer(history or [])
    if history:  # chat_protocol.md section 1: answer the new message in this context
        user = f"{history_block(history)}\n\n{user}"
        if previous and not grading and _asks_again(question, history):
            user += (
                "\n\nNote (from code): you already explained this topic in your last answer and "
                "the student is asking again. Explain it a different way, as the protocol says."
            )
    if grading:  # Hà's TEST_AI 05: "c" was answered with an unrelated explanation
        user += (
            "\n\nNote (from code): the student's message is their answer to your latest "
            "multiple-choice question in this conversation. Say first whether it is right or "
            "wrong and which option is correct, then explain why in two or three sentences. In "
            "a quiz of several questions, keep the running score and always end with the next "
            "question and its options A-D on separate lines; after the last one give the final "
            "score. Do not explain another topic."
        )
    if mood == "stressed":  # chat_protocol.md section 5: supporter line first, then teach
        user = f"Student mood: stressed\n{user}"
    card = name == "general_question"  # the card carries its own rules; no chat_protocol appended
    if not protocol:
        return llm.generate_text(render_card(name) if card else load_prompt(name), user), checks
    system = render_card(name) if card else _with_protocol(name)
    text = _tidy(llm.generate_text(system, user))
    if hits and NOT_IN_SOURCES in text:  # the passages found do not answer it (CHT-01)
        return text, [NOT_IN_SOURCES_CHECK]
    if grading:  # a graded answer is short and has no explanation table to pass
        return text, checks
    failed = _failed_rules(text, level, lang, hits, previous)  # no_repeat: same as last time
    if failed:
        retry = (
            f"{user}\n\n<previous_answer>\n{text}\n</previous_answer>\n"
            f"The previous answer failed these protocol rules: {', '.join(failed)}. "
            f"Rewrite it so it passes every rule for level {level}. Keep the facts"
            f"{' and the citations' if hits else ''}. Reply with the new answer only."
        )
        if "no_repeat" in failed:
            retry += (
                " no_repeat: it is almost the same as your last answer in the conversation. Start "
                "with one short line saying you will explain it another way, then use a different "
                "angle: an everyday analogy, smaller steps, or a different example."
            )
        try:
            second = _tidy(llm.generate_text(system, retry))
        except LLMError:
            second = ""
        failed_again = _failed_rules(second, level, lang, hits, previous) if second else failed
        if len(failed_again) < len(failed):
            text, failed = second, failed_again
    return text, checks + ([] if failed else ["protocol"])


def _failed_rules(
    text: str, level: str, lang: str, hits: list[SearchHit], previous: str
) -> list[str]:
    """The protocol rules this answer fails, plus no_repeat when it repeats the last answer."""
    failed = check_answer(text, level, lang, bool(hits))
    if previous and word_overlap(text, previous) > REPEAT_LIMIT:
        failed.append("no_repeat")
    return failed


def _asks_again(question: str, history: History) -> bool:
    """The student asks about the topic just explained: no topic of their own ("giảng cho mình
    đc chứ"), or the same topic again ("c++ pointer" after a pointer question)."""
    topic = topic_of(question)
    earlier = " ".join(last_student_texts(history)).lower()
    return not topic or topic.lower() in earlier


REVEAL = re.compile(
    r"(xem\s+lời\s+giải|cho\s+(mình|tôi|em)\s+(xem\s+)?(đáp\s+án|lời\s+giải)|giải\s+luôn|"
    r"show\s+(me\s+)?the\s+(full\s+)?(solution|answer)|just\s+tell\s+me|full\s+solution)",
    re.IGNORECASE,
)


def _history_block(history: History) -> str:
    if not history:
        return "<history>\n(none: this is the start of the lesson)\n</history>"
    return history_block(history, "history", GUIDED_CHARS, GUIDED_BUDGET).replace(
        'role="assistant"', 'role="tutor"'
    )


def compose_guided(
    llm: "LLMClient",
    message: str,
    lang: str,
    hits: list[SearchHit],
    history: list[tuple[str, str]],
    mood: str | None = None,
    flagged_ids: set[int] = frozenset(),
) -> tuple[str, list[str]]:
    """One guided tutor turn (CHT-14), checked by `check_guided`; rewritten once if it fails.

    Returns the text and the checks it passed ("guided" when every rule holds). Raises LLMError.
    """
    language = "Vietnamese" if lang == "vi" else "English"
    parts = [
        f"Reply in {language}.",
        f"Student asked for the full solution: {'yes' if REVEAL.search(message) else 'no'}",
    ]
    if mood == "stressed":
        parts.append("Student mood: stressed")
    parts.append(_history_block(history))
    if hits:
        parts.append(_sources_block(hits, flagged_ids))
    parts.append(f"<message>{message}</message>")
    user = "\n".join(parts)
    system = load_prompt("guided_tutor")
    text = _tidy(llm.generate_text(system, user))
    failed = check_guided(text, lang, bool(hits))
    if failed:
        retry = (
            f"{user}\n\n<previous_answer>\n{text}\n</previous_answer>\n"
            f"The previous answer failed these rules: {', '.join(failed)}. Rewrite it so it passes "
            "every rule. Reply with the new answer only."
        )
        try:
            second = _tidy(llm.generate_text(system, retry))
        except LLMError:
            second = ""
        failed_again = check_guided(second, lang, bool(hits)) if second else failed
        if len(failed_again) < len(failed):
            text, failed = second, failed_again
    checks = ["guided"] + (["sources_attached"] if hits else [])
    if history:
        checks.append("history")
    return text, checks if not failed else [c for c in checks if c != "guided"]


def guided_answer(ctx: "Context", hits: list[SearchHit], mood: str | None) -> Response:
    """Guided tutor mode (CHT-14): one step, one question, full solution only after a try."""
    replies = GUIDED_REPLIES[ctx.lang]
    try:
        passages = _full_passages(ctx, hits)
        text, checks = compose_guided(
            ctx.llm,
            ctx.request.text,
            ctx.lang,
            passages,
            ctx.history,
            mood,
            flagged_ids=_flagged_ids(ctx, hits),
        )
    except LLMError:
        return Response(route=Route.fallback, text=msg("ai_unavailable_no_hits", ctx.lang))
    return Response(
        route=ctx.decision.route,
        text=text,
        sources=_as_sources(hits),
        checks_passed=checks,
        quick_replies=replies,
    )


def clarify(ctx: "Context") -> Response:
    """Ask one question with quick-reply chips (CHT-04)."""
    return Response(
        route=Route.clarify, text=msg("clarify", ctx.lang), quick_replies=QUICK_REPLIES[ctx.lang]
    )


def decline(ctx: "Context") -> Response:
    """Politely refuse cheating or off-topic requests and offer what StudyMate can do (CHT-05)."""
    key = "decline_cheating" if "integrity" in ctx.decision.reason else "decline_off_topic"
    return Response(route=Route.decline, text=msg(key, ctx.lang), checks_passed=["policy"])


GENERAL_MAX_WORDS = 120  # the prompt asks for 80; this is the hard cap if the model runs long
WEEKDAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "vi": ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"],
}


def local_now() -> datetime:
    """Now in APP_TIMEZONE (the student's wall clock)."""
    return utcnow().astimezone(ZoneInfo(get_settings().APP_TIMEZONE))


def _date_line(now: datetime, lang: str) -> str:
    day = WEEKDAYS["vi" if lang == "vi" else "en"][now.weekday()]
    if lang == "vi":
        return f"{day}, {now:%d/%m/%Y}, {now:%H:%M}"
    return f"{day}, {now.day} {now:%B %Y}, {now:%H:%M}"


def _cap_words(text: str, limit: int = GENERAL_MAX_WORDS) -> str:
    words = text.split()
    return text if len(words) <= limit else " ".join(words[:limit]) + "…"


def _web_searches_today(ctx: "Context") -> int:
    """Web answers this student got in the last 24 hours (IDEA-001 Phase 5)."""
    since = utcnow() - timedelta(days=1)
    rows = ctx.db.scalars(
        select(RequestLogRow.id).where(
            RequestLogRow.user_id == ctx.user.id,
            RequestLogRow.route == Route.web.value,
            RequestLogRow.created_at >= since,
        )
    ).all()
    return len(rows)


def _general_instead(ctx: "Context", key: str, checks: list[str]) -> Response:
    """Say why the web was not used, then a general answer (IDEA-001 Phase 5)."""
    note = msg(key, ctx.lang)
    level = EXPLAIN_LEVEL
    try:
        general, passed = compose_answer(
            ctx.llm, ctx.request.text, level, ctx.lang, [], history=ctx.history
        )
    except LLMError:
        return Response(route=Route.web, text=note.rstrip(":") + ".", checks_passed=checks)
    return Response(route=Route.web, text=f"{note}\n\n{general}", checks_passed=checks + passed)


def answer_from_web(ctx: "Context") -> Response:
    """Answer "tìm trên mạng ..." from web search results with [W1] links (IDEA-001 Phase 5,
    ADR 0011). Only the topic is sent to the search service; results are untrusted data."""
    from src.orchestrator import course

    if course.wants_course(ctx.request.text):  # CHT-16: "lên mạng soạn giáo trình môn …"
        return course.answer_with_course(ctx)
    settings = get_settings()
    query = course.resolve_this_subject(web_query(ctx.request.text), ctx.history)
    if len(query.split()) < 2:  # "tìm trên mạng đi": search the topic of the chat
        query = " ".join(f"{topic_with_history('', ctx.history)} {query}".split())
    if not query:
        return Response(route=Route.clarify, text=msg("web_what", ctx.lang))
    if not settings.TAVILY_API_KEY:
        return _general_instead(ctx, "web_off", ["web_off"])
    if _web_searches_today(ctx) >= settings.WEB_SEARCH_PER_DAY:
        return _general_instead(ctx, "web_limit", ["web_limit"])
    ctx.step(ChatStreamStep.searching_web)
    try:
        results = search_web(query)
    except WebSearchError:
        return _general_instead(ctx, "web_failed", ["web_failed"])
    if not results:
        return _general_instead(ctx, "web_none", ["web_none"])
    user = (
        f"Explanation level: {EXPLAIN_LEVEL}\nReply in language: {ctx.lang}\n\n"
        f"{web_block(results)}\n\nQuestion: {ctx.request.text}"
    )
    if ctx.history:
        user = f"{history_block(ctx.history)}\n\n{user}"
    label = msg("from_web", ctx.lang)
    try:
        answer = _tidy(ctx.llm.generate_text(load_prompt("web_answer"), user))
        text, checks = f"{label}\n\n{answer}", ["web_sources_attached", "labelled"]
    except LLMError:  # the links still help without the AI
        links = "\n".join(f"- [{r.title}]({r.url})" for r in results)
        text, checks = f"{msg('web_links_only', ctx.lang)}\n\n{links}", ["fallback_links"]
    return Response(
        route=Route.web,
        text=text,
        web_sources=results,
        checks_passed=checks,
        quick_replies=teacher_replies(query, ctx.lang, ctx.history),  # the topic, not "tìm..."
    )


def general(ctx: "Context") -> Response:
    """Briefly answer a short harmless general question; date and time by code (CHT-05, ADR 0006).

    Never cites files and never changes data. Live data (weather, scores) is not available, so
    the prompt makes the model say so.
    """
    now = local_now()
    if ctx.decision.reason == CRISIS_REASON:
        # Include code-fixed SafetyBannerPart (S11).
        contacts = [HelpContact(label="Cấp cứu" if ctx.lang == "vi" else "Emergency", number="115")]
        if ctx.level in (LearnerLevel.primary, LearnerLevel.middle, LearnerLevel.high):
            contacts.append(
                HelpContact(
                    label="Tổng đài bảo vệ trẻ em" if ctx.lang == "vi" else "Child helpline",
                    number="111",
                )
            )
        return Response(
            route=Route.general,
            text=msg("support_crisis", ctx.lang),
            parts=[SafetyBannerPart(id="safety", contacts=contacts), TextPart()],
            checks_passed=["safety_text"],
        )
    if ctx.decision.reason == SUPPORT_REASON:
        return support(ctx, now)
    if ctx.decision.reason == DATE_REASON:
        text = msg("general_date", ctx.lang, when=_date_line(now, ctx.lang))
        return Response(route=Route.general, text=text, checks_passed=["policy", "rules_answer"])
    language = "Vietnamese" if ctx.lang == "vi" else "English"
    user = (
        f"Now: {_date_line(now, 'en')} ({get_settings().APP_TIMEZONE}). Reply in {language}.\n"
        f"{history_block(ctx.history)}\n"
        f"<question>{ctx.request.text}</question>"
    )
    try:
        answer = ctx.llm.generate_text(load_prompt("general_knowledge"), user)
    except LLMError:
        return Response(route=Route.general, text=msg("general_unavailable", ctx.lang))
    return Response(route=Route.general, text=_cap_words(answer), checks_passed=["policy", "short"])


_SINGLE_SESSION_RE = re.compile(
    r"\b(đặt\s+lịch(?:\s+(?:ôn|học))?|xếp\s+buổi(?:\s+(?:ôn|học))|"
    r"schedule\s+a\s+(?:study\s+|review\s+)?session|book\s+a\s+session)\b",
    re.IGNORECASE,
)
_ADD_TASK_WORDS = re.compile(r"\b(thêm|nộp|add|new)\b", re.IGNORECASE)


SCHEDULE_TURNS = 6  # recent turns the schedule edit reader sees, for follow-ups (ADR 0019)
_CLASH_VI = {
    "Outside your free time": "giờ đó nằm ngoài thời gian rảnh của bạn",
    "Overlaps another session": "trùng với một buổi học khác",
    "After the task's deadline": "buổi học sẽ nằm sau hạn nộp",
    "Cannot move a session into the past": "giờ đó đã qua",
    "Session exceeds day bounds": "buổi học sẽ vượt quá cuối ngày",
    "No free time": "ngày đó không còn giờ trống",
}


def _roadmap_sources(ctx: "Context") -> tuple[list[SearchHit], set[int]]:
    """Retrieve up to RETRIEVAL_TOP_K passages when a roadmap names or attaches files (CHT-07)."""
    settings = get_settings()
    use_files = bool(ctx.request.attached_file_ids) or asks_for_files(ctx.request.text)
    if not use_files:
        return [], set()
    ctx.step(ChatStreamStep.searching_files)
    hits = search(
        ctx.db,
        ctx.user.id,
        ctx.request.text,
        top_k=settings.RETRIEVAL_TOP_K,
        file_ids=ctx.request.attached_file_ids or None,
    )
    hits = [h for h in hits if h.score >= settings.RETRIEVAL_MIN_SCORE]
    if not hits and ctx.request.attached_file_ids:
        hits = _opening_passages(ctx, settings.RETRIEVAL_TOP_K)
    if not hits:
        return [], set()
    return hits, _flagged_ids(ctx, hits)


def _format_roadmap_reply(tasks: list[TaskCreate], now: datetime, lang: str) -> str:
    """Format a concise milestone list and 14-day horizon note for the chat message (CHT-02)."""
    from src.planner.scheduler import HORIZON_DAYS

    tz = ZoneInfo(get_settings().APP_TIMEZONE)
    lines = [msg("roadmap_found", lang), ""]
    beyond_horizon = False
    horizon_end = now.date() + timedelta(days=HORIZON_DAYS)
    for i, task in enumerate(tasks, 1):
        local_dl = task.deadline.astimezone(tz)
        if local_dl.date() > horizon_end:
            beyond_horizon = True
        hours = task.est_hours if task.est_hours is not None else 2.0
        unit = "giờ" if lang == "vi" else "h"
        lines.append(
            f"{i}. **{task.title}** — {hours:g} {unit} (hạn {local_dl:%d/%m})"
            if lang == "vi"
            else f"{i}. **{task.title}** — {hours:g} {unit} (due {local_dl:%d/%m})"
        )
    if beyond_horizon:
        lines.extend(["", msg("roadmap_horizon_note", lang)])
    return "\n".join(lines)


def _handle_roadmap(ctx: "Context", now: datetime) -> Response:
    """Generate roadmap milestones as a task_confirm card; never saves automatically (CHT-02)."""
    from src.planner import service as planner

    for file_id in ctx.request.attached_file_ids:
        row = ctx.db.get(StoredFileRow, file_id)
        if row and row.user_id == ctx.user.id and row.status == FileStatus.processing.value:
            return Response(route=Route.planner, text=msg("file_processing", ctx.lang))

    hits, flagged = _roadmap_sources(ctx)
    sources_block = _sources_block(_full_passages(ctx, hits), flagged) if hits else ""
    level = ctx.level.value if ctx.level is not None else None
    try:
        parsed = planner.generate_roadmap_tasks(
            ctx.db,
            ctx.user,
            ctx.request.text,
            ctx.llm,
            sources_block=sources_block,
            level=level,
            lang=ctx.lang,
        )
    except AppError as exc:
        if exc.code != "NO_COURSE":
            return Response(route=Route.planner, text=exc.message)
        answer = answer_question(ctx)
        answer.text = f"{msg('plan_in_words', ctx.lang)}\n\n{answer.text}"
        return answer
    except LLMError:
        return Response(route=Route.planner, text=msg("roadmap_unavailable", ctx.lang))

    if parsed.tasks:
        from src.butler import service as butler

        proposed = [("task.add", task.model_dump(mode="json")) for task in parsed.tasks]
        reply = butler.plan_in_chat(
            ctx.db, ctx.user, ctx.request.conversation_id, ctx.request.text, None, proposed
        )
        checks = ["roadmap", "parsed", f"butler_{reply.kind}"]
        if hits:
            checks.append("sources_attached")
        return Response(
            route=Route.planner,
            text=f"{_format_roadmap_reply(parsed.tasks, now, ctx.lang)}\n\n{reply.text}",
            sources=_as_sources(hits),
            checks_passed=checks,
        )
    return Response(
        route=Route.planner,
        text=parsed.question or msg("no_tasks_to_plan", ctx.lang),
    )


def _session_create_card(ctx: "Context", now: datetime) -> Response:
    """Build a session_create confirm card without saving anything to the DB (S22)."""
    from src.planner import chat_actions as actions
    from src.planner import quick_add
    from src.planner import service as planner

    text = ctx.request.text
    open_tasks = [
        t for t in planner.list_tasks(ctx.db, ctx.user) if t.status != TaskStatus.done.value
    ]
    codes = actions._course_codes(ctx.db, ctx.user)
    matches = actions.match_tasks(text, open_tasks, codes)
    task = matches[0] if matches else None
    low = text.lower()
    day = quick_add._find_date(low, now.date()) or (now.date() + timedelta(days=1))
    part_of_day = actions._part_of_day(text)
    if part_of_day == (17 * 60, 24 * 60):
        start_str, end_str = "19:00:00", "20:00:00"
    elif part_of_day == (12 * 60, 17 * 60):
        start_str, end_str = "14:00:00", "15:00:00"
    else:
        start_str, end_str = "09:00:00", "10:00:00"

    def session_card(chosen: "TaskRow | None") -> ActionCard:
        return ActionCard(
            type=ActionType.session_create,
            payload={
                "task_id": chosen.id if chosen is not None else None,
                "task_title": chosen.title if chosen is not None else text.strip()[:120],
                "on_date": day.isoformat(),
                "start": start_str,
                "end": end_str,
            },
        )

    if task is None and open_tasks:
        # No task was named: never bind the session to an arbitrary one, the student picks.
        options = [
            {"label": t.title, "card": session_card(t).model_dump(mode="json")}
            for t in open_tasks[: actions.MAX_OPTIONS]
        ]
        card = ActionCard(type=ActionType.task_pick, payload={"options": options})
    else:
        card = session_card(task)
    return Response(
        route=Route.planner,
        text=msg("session_create_card", ctx.lang),
        action=card,
        parts=[TextPart(), ActionPart(id="session-create", card=card)],
        checks_passed=["parsed", "needs_confirm"],
    )


SCHEDULE_TURNS = 6  # recent turns the schedule edit reader sees, for follow-ups (ADR 0019)
_CLASH_VI = {
    "Outside your free time": "giờ đó nằm ngoài thời gian rảnh của bạn",
    "Overlaps another session": "trùng với một buổi học khác",
    "After the task's deadline": "buổi học sẽ nằm sau hạn nộp",
    "Cannot move a session into the past": "giờ đó đã qua",
    "Session exceeds day bounds": "buổi học sẽ vượt quá cuối ngày",
    "No free time": "ngày đó không còn giờ trống",
}


def plan_by_chat(ctx: "Context") -> Response:
    """Schedule commands go to the butler (v2 WP20, D24 item 8): the plan in words, nothing
    changes before the student's own-words yes; progress questions are answered by code (PRG-01).
    Replaces the chat's confirm cards and the plan preview (CHT-02)."""
    from src.butler import service as butler
    from src.planner import chat_actions as actions
    from src.planner import service as planner

    now = planner.local_now()
    text = ctx.request.text
    if actions.detect_op(text) == ChatActionOp.progress and not actions.is_plan_request(text):
        return progress_answer(ctx)  # numbers by code, no AI needed (PRG-01)
    if planner.is_roadmap_request(text) and actions.detect_op(text) is None:
        return _handle_roadmap(ctx, now)
    if not actions.is_plan_request(text) and _SINGLE_SESSION_RE.search(text):
        return _session_create_card(ctx, now)  # one study session keeps its card (S22, frozen)
    from src.models.tables import CourseRow

    if ctx.db.query(CourseRow).filter(CourseRow.user_id == ctx.user.id).first() is None:
        # CHT-05: with no course yet the teacher writes the plan in words and saves nothing
        answer = answer_question(ctx)
        answer.text = f"{msg('plan_in_words', ctx.lang)}\n\n{answer.text}"
        return answer
    try:
        reply = butler.plan_in_chat(
            ctx.db, ctx.user, ctx.request.conversation_id, text, ctx.request.page_context
        )
    except AppError as exc:
        if exc.code != "NO_COURSE":
            return Response(route=Route.planner, text=exc.message)
        # CHT-05: with no course yet the teacher writes the plan in words and saves nothing
        answer = answer_question(ctx)
        answer.text = f"{msg('plan_in_words', ctx.lang)}\n\n{answer.text}"
        return answer
    if reply.kind == "clarify" and _ADD_TASK_WORDS.search(text):
        if not planner.has_task_details(text):  # a new task without details: one question (S20)
            from src.orchestrator import teaching

            question = None
            try:
                question = planner.parse_tasks(ctx.db, ctx.user, text, ctx.llm).question
            except AppError:
                pass
            return teaching.schedule_interview_turn(
                ctx, slot="deadline", fallback_q=question or msg("no_tasks_to_plan", ctx.lang)
            )
    return Response(route=Route.planner, text=reply.text, checks_passed=[f"butler_{reply.kind}"])


def progress_answer(ctx: "Context") -> Response:
    """This week's planned vs actual hours, streak, courses and next deadline; no AI (PRG-01)."""
    from src.planner import service as planner
    from src.progress import service as progress

    week = progress.week_progress(ctx.db, ctx.user)
    if not week.has_data:
        return Response(
            route=Route.planner,
            text=msg("progress_empty", ctx.lang),
            checks_passed=["rules_answer"],
        )
    planned = sum(d.planned_minutes for d in week.days) / 60
    actual = sum(d.actual_minutes for d in week.days) / 60
    lines = [
        msg(
            "progress_summary",
            ctx.lang,
            actual=f"{actual:.1f}",
            planned=f"{planned:.1f}",
            streak=str(week.streak_days),
        ),
        "",
    ]
    for c in progress.course_progress(ctx.db, ctx.user):
        if c.tasks_total:
            lines.append(
                msg(
                    "progress_course",
                    ctx.lang,
                    code=c.code,
                    done=str(c.tasks_done),
                    total=str(c.tasks_total),
                    hours=f"{c.hours_done:g}",
                )
            )
    open_tasks = [
        t
        for t in planner.list_tasks(ctx.db, ctx.user)
        if t.status != TaskStatus.done.value and t.deadline > utcnow()
    ]
    if open_tasks:
        first = open_tasks[0]
        when = first.deadline.astimezone(planner.local_now().tzinfo).strftime("%Y-%m-%d %H:%M")
        lines += ["", msg("progress_next", ctx.lang, title=first.title, when=when)]
    return Response(
        route=Route.planner, text="\n".join(lines).strip(), checks_passed=["rules_answer"]
    )


def _exam_card(ctx: "Context", quiz: bool) -> Response:
    from src.exams import service as exams

    route = Route.quiz if quiz else Route.exam
    exam, warnings = exams.parse_exam_request(
        ctx.db, ctx.user, ctx.request.text, quiz, ctx.llm, ctx.request.attached_file_ids
    )
    if exam is None:
        return Response(route=route, text=msg("ask_exam_source", ctx.lang))
    payload = {"exam": exam.model_dump(mode="json"), "warnings": warnings, "quiz": quiz}
    return Response(
        route=route,
        text=msg("quiz_card" if quiz else "exam_card", ctx.lang),
        action=ActionCard(type=ActionType.exam_settings, payload=payload),
        checks_passed=["parsed", "needs_confirm"],
    )


def quiz_in_chat(ctx: "Context") -> Response:
    """Offer a 5-question quiz from the user's files; Start creates it (CHT-06)."""
    return _exam_card(ctx, quiz=True)


def exam_from_chat(ctx: "Context") -> Response:
    """Editable exam settings card; Create calls POST /exams (EXM-15)."""
    return _exam_card(ctx, quiz=False)
