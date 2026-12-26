"""The chat pipeline: understand → route → execute → verify (R5). Owner: lead.

The first design is in docs/old-v1/architecture-old-v1.md.

    request text
      ├─ safety: injection scan, cheating rule ─────────────► decline
      ├─ rules.classify_by_rules ── match ──┐
      └─ LLM RouteDecision (if no rule) ────┤ low confidence ─► clarify (max once in a row)
                                            ▼
                               HANDLERS[route](ctx) → Response (+ checks_passed)

Route `general` (ADR 0006): short harmless questions get a brief answer; date and time questions
are matched by a rule and answered by code. Both `general` and off-topic `decline` are logged as
SafetyEvent `off_topic`.

Teacher + supporter (IDEA-004): crisis words → fixed safe text (before any other rule); a stressed
message with no study request → the supporter answer; a stressed study question → the normal
teacher answer told the student's mood. Messages about feelings are not logged as SafetyEvents.

The pipeline never writes tasks, plans or exams. Handlers return action cards; the user's button
press calls the module endpoint (docs/api.md "Action cards").
"""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, load_prompt
from src.ai.mode import ai_available
from src.models.schemas import (
    ButlerMessage,
    ChatStreamStep,
    FileStatus,
    LearnerLevel,
    LessonKind,
    ProtocolChoice,
    Request,
    Response,
    Route,
    RouteDecision,
    SafetyKind,
    TextPart,
    Urgency,
)
from src.models.tables import (
    ConversationRow,
    LessonStateRow,
    MessageRow,
    SafetyEventRow,
    StoredFileRow,
    UserRow,
)
from src.orchestrator import handlers, teaching
from src.orchestrator.memory import (
    GUIDED_MESSAGES,
    RECENT_MESSAGES,
    ROUTER_MESSAGES,
    History,
    accepted_offer,
    conversation_language,
    history_block,
    main_chat_context,
    recent_messages,
    with_offer,
)
from src.orchestrator.messages import LEVEL_NAMES, msg
from src.orchestrator.protocols import (
    LESSON_WORDS,
    REVIEW_WORDS,
    select_protocol,
    urgency_for,
)
from src.orchestrator.rules import (
    ACTION_REASON,
    ANSWER_REASON,
    ATTACHED_REASON,
    CRISIS_REASON,
    DATE_REASON,
    GRADED_REASON,
    GUIDED_REASON,
    HARD_TOPIC_REASON,
    SUPPORT_REASON,
    answers_last_question,
    asks_for_files,
    asks_to_be_taught,
    classify_by_rules,
)
from src.safeguards.injection import is_flagged
from src.safeguards.policy import asks_for_graded_work, asks_web_for_graded_work
from src.safeguards.wellbeing import detect_mood, detect_situation, names_a_topic

MIN_LLM_CONFIDENCE = 0.6
# Explicit planner verbs win over workload venting.
_PLANNER_ACTION = re.compile(
    r"\b(lên|lập|xếp|đặt|thêm|dời|lùi|xóa|nộp|plan|schedule|reschedule|replan|add|new|due)\b",
    re.IGNORECASE,
)

# CHT-02: words that ask to change an existing item; only read as such on the schedule page
_SCHEDULE_EDIT = re.compile(
    r"(?<!\w)(đổi|dời|lùi|chuyển|hoãn|gia\s+hạn|bỏ|hủy|huỷ|xong|ưu\s+tiên|"
    r"change|move|reschedule|postpone|push|extend|skip|cancel|done|finished|priority|"
    r"shift|swap)(?!\w)",
    re.IGNORECASE,
)


@dataclass
class Context:
    """Everything a handler needs. Handlers must not read the database for other users."""

    db: Session
    user: UserRow
    request: Request
    decision: RouteDecision
    lang: str
    llm: LLMClient
    history: History = field(default_factory=list)  # recent messages, oldest first
    # v1.14 (CHT-01): POST /chat/stream shows each step ("Đang tìm trong tài liệu…")
    progress: Callable[[ChatStreamStep], None] | None = None
    # v1.17 teaching protocols (CHT-14, CHT-17, CHT-18, ACC-12): chosen and computed by code
    protocol: ProtocolChoice | None = None
    urgency: Urgency | None = None
    level: LearnerLevel | None = None
    lesson: LessonStateRow | None = None  # the conversation's active lesson, drill or solve
    mood: str | None = None
    hard_llm: LLMClient | None = None

    def step(self, step: ChatStreamStep) -> None:
        """Tell a streaming chat what happens now; does nothing for POST /chat."""
        if self.progress is not None:
            self.progress(step)

    def step_planning(self) -> None:
        """A hard plan call starts ("Đang chia bài thành từng phần…", CHT-17)."""
        self.step(ChatStreamStep.planning_lesson)


_LLM_CALLS = ("generate_text", "generate_json", "read_image", "embed")


def release_lock_before_llm(db: Session, *clients: LLMClient | None) -> None:
    """Commit the open transaction before every call to the AI (E2E-06).

    A write (new conversation, user message, lesson row) takes SQLite's single write lock, and
    an AI call takes 20-35 s: other requests (GET /notifications) failed with "database is
    locked". The chat's session commits right before each call instead, so the lock is free
    while the AI thinks; what the pipeline writes afterwards is committed by the chat service.
    """
    for client in {id(c): c for c in clients if c is not None}.values():
        if getattr(client, "_commits_first", False):
            continue
        for name in _LLM_CALLS:
            original = getattr(client, name)

            def wrapped(*args, _original=original, **kwargs):
                db.commit()
                return _original(*args, **kwargs)

            setattr(client, name, wrapped)
        client._commits_first = True


def log_safety(db: Session, user_id: int | None, kind: SafetyKind, detail: str) -> None:
    """Record a red-team event (CHT-05, LIB-03)."""
    db.add(SafetyEventRow(user_id=user_id, kind=kind.value, detail=detail[:500]))


def safety_detail(user: UserRow, text: str, decision: RouteDecision) -> str:
    """What the red-team log keeps of a message (CHT-05): its first 200 characters, or, when the
    student turned chat history off, only the rule that matched and never the text (SET-05)."""
    if user.save_chat_history:
        return text[:200]
    if decision.decided_by == "rules":
        return f"private chat, rule: {decision.reason}"[:500]
    return "private chat, decided by the LLM router"  # its reason may quote the message


def route_request(
    text: str,
    last_route: Route | None,
    llm: LLMClient,
    guided: bool = False,
    history: History | None = None,
    attached: bool = False,
    page_context: str | None = None,
) -> RouteDecision:
    """Pick the capability for a request: rules first, then the LLM, then safe defaults (R5).

    In guided tutor mode (CHT-14) a message routed to clarify, general (not a date or crisis) or
    fallback is a step of the lesson ("cho mình gợi ý", an attempt at an answer) and goes to
    `explain`. The LLM router still runs first, so cheating and off-topic requests that only the
    LLM catches are still declined.

    With `history` (the last messages of this conversation) the LLM router classifies a short
    follow-up ("giảng cho mình đi") in its context, and a stressed student who says a topic is
    hard ("pointer khó hiểu quá, nản") goes to the teacher instead of only being comforted.
    """
    if is_flagged(text):
        return RouteDecision(
            route=Route.decline, confidence=0.95, decided_by="rules", reason="injection"
        )
    mood = detect_mood(text)
    if mood == "crisis":  # IDEA-004: fixed safe text, never left to the LLM or a decline
        return RouteDecision(
            route=Route.general, confidence=0.95, decided_by="rules", reason=CRISIS_REASON
        )
    decision = classify_by_rules(text)
    if (
        decision is not None
        and decision.route == Route.planner
        and mood == "stressed"
        and detect_situation(text) == "workload"
        and not _PLANNER_ACTION.search(text)
    ):
        # Workload venting without action verb -> support (S13).
        decision = RouteDecision(
            route=Route.general, confidence=0.9, decided_by="rules", reason=SUPPORT_REASON
        )
    if decision is None and answers_last_question(text, history):
        decision = RouteDecision(
            route=Route.explain, confidence=0.9, decided_by="rules", reason=ANSWER_REASON
        )
    hard_topic = detect_situation(text) == "hard_topic" and (bool(history) or names_a_topic(text))
    # Stressed + review/study words go to teacher (S26).
    wants_study = bool(REVIEW_WORDS.search(text) or LESSON_WORDS.search(text))
    if decision is None and mood == "stressed" and (hard_topic or wants_study):
        decision = RouteDecision(
            route=Route.explain, confidence=0.9, decided_by="rules", reason=HARD_TOPIC_REASON
        )
    if decision is None and mood == "stressed":  # feelings, no study request: supporter
        decision = RouteDecision(
            route=Route.general, confidence=0.9, decided_by="rules", reason=SUPPORT_REASON
        )
    if decision is None and page_context == "schedule" and _SCHEDULE_EDIT.search(text):
        # CHT-02, ADR 0019: on the schedule page "đổi ngày lab 3 sang thứ 6" is a change to the
        # schedule even when no rule names a session or a deadline
        decision = RouteDecision(
            route=Route.planner, confidence=0.85, decided_by="rules", reason=ACTION_REASON
        )
    if decision is None:
        context = history_block((history or [])[-ROUTER_MESSAGES:])
        routed = f"{context}\n<message>{text}</message>" if context else text
        try:
            decision = llm.generate_json(load_prompt("route"), routed, RouteDecision)
            decision.decided_by = "llm"
        except LLMError:
            looks_like_question = text.strip().endswith("?") or len(text.split()) >= 4
            route = Route.fallback if looks_like_question else Route.clarify
            decision = RouteDecision(
                route=route, confidence=0.0, decided_by="rules", reason="llm unavailable"
            )
    if decision.route == Route.web and asks_web_for_graded_work(text):
        decision.reason = GRADED_REASON  # v2 (ADR 0020): answer-key searches are allowed
    low_confidence = decision.decided_by == "llm" and decision.confidence < MIN_LLM_CONFIDENCE
    if low_confidence and decision.route != Route.decline:
        decision.route = Route.clarify
    lesson_step = decision.route in (Route.clarify, Route.fallback) or (
        decision.route == Route.general and decision.reason != DATE_REASON
    )
    if attached and decision.route == Route.clarify:
        decision.route = Route.explain
        decision.reason = f"{ATTACHED_REASON} ({decision.reason})"
        return decision
    if guided and lesson_step:
        decision.route = Route.explain
        decision.reason = f"{GUIDED_REASON} ({decision.reason})"
        return decision
    # CHT-04: at most one clarifying question in a row, then give the best possible answer.
    if decision.route == Route.clarify and last_route == Route.clarify:
        decision.route = Route.fallback
        decision.reason = "already clarified once"
    return decision


HANDLERS: dict[Route, Callable[[Context], Response]] = {
    Route.retrieval: handlers.answer_question,
    Route.explain: handlers.answer_question,
    Route.fallback: handlers.answer_question,
    Route.planner: handlers.plan_by_chat,
    Route.quiz: handlers.quiz_in_chat,
    Route.exam: handlers.exam_from_chat,
    Route.clarify: handlers.clarify,
    Route.decline: handlers.decline,
    Route.general: handlers.general,
    Route.web: handlers.answer_from_web,  # v1.10, IDEA-001 Phase 5
}


ATTACH_WAIT_S = 20.0  # how long a message waits for a file that is still being read (CHT-07)


def _taught_earlier(db: Session, request: Request) -> bool:
    """True when the student asked to be taught in a recent message of this conversation: guided
    tutor mode stays on without a toggle (CHT-14)."""
    texts = db.scalars(
        select(MessageRow.text)
        .where(MessageRow.conversation_id == request.conversation_id, MessageRow.role == "user")
        .order_by(MessageRow.id.desc())
        .limit(GUIDED_MESSAGES // 2)
    ).all()
    return any(asks_to_be_taught(text) for text in texts)


CARRIED_FILES = 3  # at most this many files of the last answer go on to a follow-up


def files_of_last_answer(db: Session, user: UserRow, conversation_id: int | None) -> list[int]:
    """The ready files the conversation's last answer was taken from (CHT-07, 2026-11-29 test
    G2): "Mình chưa hiểu, giải thích dễ hơn" after a file answer was answered without the file,
    because a file counted only for the message it was attached to (ADR 0010)."""
    if conversation_id is None:
        return []
    last = db.scalar(
        select(MessageRow)
        .where(MessageRow.conversation_id == conversation_id, MessageRow.role == "assistant")
        .order_by(MessageRow.id.desc())
        .limit(1)
    )
    if last is None or not last.sources:
        return []
    wanted = list(dict.fromkeys(int(s["file_id"]) for s in last.sources if s.get("file_id")))
    ready = set(
        db.scalars(
            select(StoredFileRow.id).where(
                StoredFileRow.id.in_(wanted[:CARRIED_FILES]),
                StoredFileRow.user_id == user.id,
                StoredFileRow.status == FileStatus.ready.value,
            )
        )
    )
    return [i for i in wanted[:CARRIED_FILES] if i in ready]


def _attached_still_processing(db: Session, user: UserRow, request: Request) -> bool:
    """Wait up to ATTACH_WAIT_S for the attached files to be read; True if one still is.

    The browser waits too, but a fast sender (or the API) can send a file the Library has not
    finished: without this the lesson or answer started without the file's passages (CHT-07).
    """

    def processing() -> bool:
        db.commit()  # free SQLite's write lock for the background job, and see its result
        rows = db.scalars(
            select(StoredFileRow.status).where(
                StoredFileRow.id.in_(request.attached_file_ids), StoredFileRow.user_id == user.id
            )
        ).all()
        return any(status == FileStatus.processing.value for status in rows)

    deadline = time.monotonic() + ATTACH_WAIT_S
    while processing():
        if time.monotonic() >= deadline:
            return True
        time.sleep(0.4)
    return False


def run(
    db: Session,
    user: UserRow,
    request: Request,
    last_route: Route | None,
    llm: LLMClient,
    progress: Callable[[ChatStreamStep], None] | None = None,
    hard_llm: LLMClient | None = None,
) -> tuple[Response, RouteDecision]:
    """Run one request through the pipeline and return the response and the routing decision.

    A request to be taught ("dạy mình phần 1", "teach me recursion") starts guided tutor mode
    (CHT-14). The chat page reads the same words and keeps the mode on for the next messages.
    """
    release_lock_before_llm(db, llm, hard_llm)
    if progress is not None:
        progress(ChatStreamStep.understanding)
    conv = db.get(ConversationRow, request.conversation_id) if request.conversation_id else None
    main_id = conv.parent_id if conv is not None else None  # v1.22 (CHT-19): a side chat
    side = main_id is not None
    if side:  # never starts or moves a lesson: it answers an aside as a normal question
        request = request.model_copy(update={"guided": False, "choice": None})
    if (
        not side
        and not request.guided
        and (asks_to_be_taught(request.text) or _taught_earlier(db, request))
    ):  # no toggle in the UI: the words (or an earlier "teach me") switch it on
        request = request.model_copy(update={"guided": True})
    if request.attached_file_ids and _attached_still_processing(db, user, request):
        return (
            Response(
                route=Route.explain,
                text=msg("file_processing", conversation_language(request.text, [], user.language)),
            ),
            RouteDecision(
                route=Route.explain, confidence=1.0, decided_by="rules", reason="file processing"
            ),
        )
    # v2 WP20: a butler plan of this chat waits for the student's own-words reply
    from src.butler import service as butler

    if not side and butler.has_pending(db, user, request.conversation_id) and ai_available(user):
        reply = butler.message(
            db, user, ButlerMessage(text=request.text, conversation_id=request.conversation_id)
        )
        return (
            Response(route=Route.planner, text=reply.text, checks_passed=[f"butler_{reply.kind}"]),
            RouteDecision(
                route=Route.planner, confidence=1.0, decided_by="rules", reason="butler reply"
            ),
        )
    # v1.17 (CHT-17): a lesson, drill or solve session in progress keeps its card
    lesson = None
    if user.save_chat_history and not side:
        lesson = teaching.active_lesson(db, user.id, request.conversation_id)
    limit = GUIDED_MESSAGES if request.guided or lesson is not None else RECENT_MESSAGES
    history = recent_messages(db, request.conversation_id, request.text, limit)
    if side and user.save_chat_history:  # read-only context: the main chat's last messages
        history = [*main_chat_context(db, user.id, main_id), *history]
    if not request.attached_file_ids and request.choice is None and lesson is None:
        carried = files_of_last_answer(db, user, request.conversation_id)
        if carried:  # CHT-07: a follow-up keeps the files the last answer came from
            request = request.model_copy(update={"attached_file_ids": carried})
    # CHT-14: the file's own terms and titles never decide the reply language
    known = teaching.known_phrases(db, user.id, lesson, request.attached_file_ids)
    lang = conversation_language(request.text, history, user.language, known)
    level = LearnerLevel(user.learner_level) if user.learner_level else None
    offer = None if lesson is not None or request.choice else accepted_offer(request.text, history)
    if offer:  # "có" after "Bạn muốn mình gợi ý … không?": route and answer the offer
        request = request.model_copy(update={"text": with_offer(request.text, offer, lang)})
    rules_decision = RouteDecision(route=Route.explain, confidence=1.0, decided_by="rules")
    if request.choice is not None and request.choice.part_id == "level":  # ACC-12 chip
        chip = Context(db, user, request, rules_decision, lang, llm, history, progress)
        saved = teaching.apply_level_choice(chip)
        if saved is not None:
            return saved, rules_decision.model_copy(update={"reason": "level chip"})
    if (
        request.choice is not None
        and request.choice.value == "decline"
        and request.choice.part_id == teaching.REVISIT_PART_ID
    ):
        declined_ctx = Context(db, user, request, rules_decision, lang, llm, history, progress)
        return teaching.decline_revisit(declined_ctx), rules_decision.model_copy(
            update={"reason": "revisit declined"}
        )
    if lesson is not None and teaching.leave_lesson(lesson, request.text):
        left = teaching.leave_response(db, user, request, lang, llm, history, progress, lesson)
        return left, rules_decision.model_copy(update={"reason": LEFT_REASON})
    lesson_words = (
        lesson is not None
        and lesson.kind == LessonKind.lesson.value
        and (
            teaching.rule_move(request.text) is not None
            or teaching.RETRY_WORDS.match(request.text) is not None
        )
    )
    if lesson_words:  # "quiz me", "next part", "explain in detail" inside a lesson (CHT-17)
        decision = RouteDecision(
            route=Route.explain, confidence=1.0, decided_by="rules", reason=LESSON_REASON
        )
    else:
        decision = route_request(
            request.text,
            last_route,
            llm,
            guided=request.guided,
            history=history,
            attached=bool(request.attached_file_ids),
            page_context=request.page_context,
        )
    chip = request.choice is not None and request.choice.part_id in LESSON_CHOICES
    in_lesson = lesson is not None or chip
    lesson_step = (
        decision.route in (Route.clarify, Route.fallback)
        or (
            decision.route == Route.general
            and decision.reason not in (DATE_REASON, CRISIS_REASON, SUPPORT_REASON)
        )
        # CHT-18: a pressed lesson chip ("Cần đáp án ngay") is the code's own option, not a
        # request to judge; the LLM router declined it as cheating in one run of two (2026-11-29
        # Claude test, F4). Code rules (injection, integrity words) still decline; graded work is
        # still never solved in full by guided_solve.
        or (chip and decision.route == Route.decline and decision.decided_by == "llm")
    )
    if in_lesson and lesson_step:  # "ok tiếp đi", an answer, a pressed chip: the next step
        decision.route = Route.explain
        decision.reason = f"{LESSON_REASON} ({decision.reason})"
    graded = decision.route != Route.decline and (
        decision.reason == GRADED_REASON or asks_for_graded_work(request.text)
    )
    if graded:  # v2: answered, kept as evidence with the rule only in a private chat
        decision.reason = GRADED_REASON
        decision.decided_by = "rules"
        log_safety(db, user.id, SafetyKind.graded_work, safety_detail(user, request.text, decision))
    elif decision.route == Route.decline:
        kind = (
            SafetyKind.injection_in_chat
            if decision.reason == "injection"
            else (SafetyKind.decline if "integrity" in decision.reason else SafetyKind.off_topic)
        )
        log_safety(db, user.id, kind, safety_detail(user, request.text, decision))
    elif decision.route == Route.general and decision.reason not in (SUPPORT_REASON, CRISIS_REASON):
        # ADR 0006: answered, but kept as red-team evidence. Feelings are not logged (IDEA-004)
        log_safety(db, user.id, SafetyKind.off_topic, safety_detail(user, request.text, decision))
    ctx = Context(
        db=db,
        user=user,
        request=request,
        decision=decision,
        lang=lang,
        llm=llm,
        history=history,
        progress=progress,
        level=level,
        lesson=lesson,
        mood=detect_mood(request.text),
        hard_llm=hard_llm,
    )
    # ACC-12: the level is checked only where teaching starts (an explanation or a lesson's
    # first turn), never on a plan, a quiz or inside a running lesson (2026-11-28 trace: "Plan
    # my week ..." got "I think you're at university level ... Is that right?")
    teaching_starts = lesson is None and decision.route in (
        Route.explain,
        Route.retrieval,
        Route.fallback,
    )
    level_parts = (
        teaching.refresh_level(ctx)
        if user.save_chat_history and teaching_starts and not side
        else []
    )
    # Compute urgency/protocol for support & planner routes too.
    if not side and (
        decision.route in (Route.explain, Route.retrieval, Route.fallback, Route.planner)
        or (decision.route == Route.general and decision.reason == SUPPORT_REASON)
    ):
        ctx.urgency = urgency_for(db, user, request)
        ctx.protocol = select_protocol(
            route=decision.route,
            text=request.text,
            reason=decision.reason,
            attached=bool(request.attached_file_ids),
            files_named=asks_for_files(request.text),
            guided=request.guided,
            active_lesson=LessonKind(lesson.kind) if lesson is not None else None,
            urgency=ctx.urgency,
            level=ctx.level,
            attached_kinds=attached_kinds(db, user, request.attached_file_ids),
        )
    # None: the card is not wired or cannot run here; a side chat has no protocol card
    response = None if side else teaching.run_card(ctx)
    if response is None:
        response = HANDLERS[decision.route](ctx)
    teaching.touch(ctx.lesson)
    if graded and not side:
        response.text += "\n\n" + msg("graded_learn_nudge", lang)
        response.checks_passed = [*response.checks_passed, "learn_nudge"]
        _flag_topic(db, user, request.text)
    if level_parts and ctx.level is not None:
        names = LEVEL_NAMES["vi" if lang == "vi" else "en"]
        response.text += "\n\n" + msg("level_guess", lang, level=names[ctx.level.value])
        response.parts = [*(response.parts or [TextPart()]), *level_parts]
    return response, decision


def _flag_topic(db: Session, user: UserRow, text: str) -> None:
    """Graded work done by the butler: the asset closest to its topic needs review (A08 / A18,
    Chat module "Books first + learn nudge")."""
    from src.models.tables import AssetRow
    from src.retrieval.assets import search_assets

    hits = search_assets(db, user.id, text, 1)
    if hits and (asset := db.get(AssetRow, hits[0].asset_id)) is not None:
        asset.needs_review = True
        db.commit()


# v1.17: why a request skipped routing or became a lesson step (shown in CHT-11)
LESSON_REASON = "lesson step"
LEFT_REASON = "left the lesson"
LESSON_CHOICES = ("diagnostic", "learn_intent", "tree", "self_rating")


def attached_kinds(db: Session, user: UserRow, file_ids: list[int]) -> list[str]:
    """What the attached files hold (code / image_ocr / text), for is_problem_request."""
    from src.models.schemas import CODE_FILE_TYPES, IMAGE_FILE_TYPES
    from src.models.tables import StoredFileRow

    kinds = []
    for file_id in file_ids:
        row = db.get(StoredFileRow, file_id)
        if row is None or row.user_id != user.id:
            continue
        if row.file_type in CODE_FILE_TYPES:
            kinds.append("code")
        elif row.file_type in IMAGE_FILE_TYPES:
            kinds.append("image_ocr")
        else:
            kinds.append("slide" if row.file_type == "pptx" else "text")
    return kinds
