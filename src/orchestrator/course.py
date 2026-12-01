"""A study course written from several web searches, with a "Save to Library" card (CHT-16,
IDEA-001; schema v1.24).

From Khoa's chat test (2026-11-29, B1): "Mình không biết gì về môn Kinh tế chính trị Mác - Lênin,
hãy lên mạng soạn cho mình một giáo trình để học" got one search on the whole sentence and
"không thể soạn trọn một giáo trình". Now code finds the subject (in the message or the
conversation), searches it four ways, and the AI writes chapters with [W] links only from those
results. Nothing is stored until the student presses the card's button (AGENTS.md 6.9); the page
then uploads the Markdown through POST /files into the folder "Giáo trình tự soạn".
"""

import re
import unicodedata
from typing import TYPE_CHECKING

from src.ai.llm import LLMError, load_prompt
from src.core.config import get_settings
from src.db import utcnow
from src.models.schemas import ActionCard, ActionType, ChatStreamStep, Response, Route, WebSource
from src.orchestrator.memory import History, last_student_texts
from src.orchestrator.messages import msg
from src.orchestrator.next_steps import topic_of
from src.retrieval.web import WebSearchError, search_web, web_block

if TYPE_CHECKING:
    from src.orchestrator.pipeline import Context

COURSE_FOLDER = "Giáo trình tự soạn"
MAX_SOURCES = 12  # web results kept for one course, after removing repeated pages
MIN_CHAPTERS = 3  # fewer "## " chapters than this asks the AI once more

COURSE_WORDS = re.compile(
    r"\b(soạn|tổng hợp|viết|tạo|làm|xây dựng|lập)\b.{0,30}"
    r"\b(giáo trình|đề cương|lộ trình học|tài liệu (để |cho mình |cho tôi |cho em )?học)\b|"
    r"\b(write|make|build|put together|create)\b.{0,30}\b(course|syllabus|study guide)\b",
    re.IGNORECASE,
)
_ABOUT_A_FILE = re.compile(r"\b(file|slide|tài liệu này|tài liệu của (mình|tôi|em))\b", re.I)
_SUBJECT = re.compile(
    r"\b(môn(\s+học)?|học phần|về|subject|course on|course about|about)\s+"
    r"(?P<subject>[^,.;:!?\n]{2,80}?)"
    r"(?=\s*(,|\.|;|:|!|\?|$|\b(hãy|và|để|giúp|cho|của trường|ở trường|please|for me)\b))",
    re.IGNORECASE,
)
_SUBJECT_WORD = re.compile(r"^(môn|học phần)(\s+học)?\s+", re.IGNORECASE)
_THIS_SUBJECT = re.compile(r"\b(môn này|môn đó|môn học này|this (subject|course)|it)\b", re.I)


def wants_course(text: str) -> bool:
    """A request to put a course together from the web, not from the student's own file."""
    return bool(COURSE_WORDS.search(text)) and not _ABOUT_A_FILE.search(text)


def subject_of(text: str, history: History | None = None) -> str:
    """The subject named after "môn" in the message or in the student's earlier messages,
    else the message's own topic ("" when none)."""
    for said in (text, *last_student_texts(history or [])):
        found = _SUBJECT.search(said)
        if found and not _THIS_SUBJECT.fullmatch(found.group("subject").strip()):
            subject = " ".join(found.group("subject").split())
            return _SUBJECT_WORD.sub("", subject)  # "về môn X" -> "X"
    return topic_of(text)


def resolve_this_subject(query: str, history: History | None) -> str:
    """ "môn này có mấy chương" searches the subject of the conversation (2026-11-29 test B2)."""
    if not _THIS_SUBJECT.search(query):
        return query
    subject = next((s for s in (subject_of(t) for t in last_student_texts(history or [])) if s), "")
    return _THIS_SUBJECT.sub(subject, query, count=1) if subject else query


def course_queries(subject: str, lang: str) -> list[str]:
    """Four searches that together cover a course: textbook, chapters, basic ideas, summary."""
    if lang == "vi":
        return [
            f"giáo trình {subject}",
            f"{subject} nội dung các chương",
            f"{subject} khái niệm cơ bản",
            f"{subject} tóm tắt kiến thức",
        ]
    return [
        f"{subject} textbook",
        f"{subject} syllabus chapters",
        f"{subject} basic concepts",
        f"{subject} summary notes",
    ]


def slug(text: str) -> str:
    """ASCII file name part: "Kinh tế chính trị Mác - Lênin" -> "kinh-te-chinh-tri-mac-lenin"."""
    folded = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    ascii_only = folded.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_only.lower()).strip("-")[:60] or "giao-trinh"


def chapter_count(markdown: str) -> int:
    return len(re.findall(r"(?m)^##\s+(Chương|Chapter)\s+\d+", markdown))


def _search_all(queries: list[str]) -> list[WebSource]:
    """Every query's results, each page once, at most MAX_SOURCES; raises WebSearchError only
    when every search failed."""
    found: list[WebSource] = []
    failures = 0
    for query in queries:
        try:
            results = search_web(query)
        except WebSearchError:
            failures += 1
            continue
        for result in results:
            if all(result.url != seen.url for seen in found):
                found.append(result)
    if failures == len(queries):
        raise WebSearchError("every course search failed")
    return found[:MAX_SOURCES]


def _file_markdown(subject: str, course: str, sources: list[WebSource], lang: str) -> str:
    day = utcnow().strftime("%d/%m/%Y")
    links = "\n".join(f"- [W{i}] [{s.title}]({s.url})" for i, s in enumerate(sources, 1))
    if lang == "vi":
        head = f"# Giáo trình: {subject}\n\n_Soạn tự động từ các nguồn trên mạng ngày {day}._"
        return f"{head}\n\n{course}\n\n## Nguồn\n\n{links}\n"
    head = f"# Course: {subject}\n\n_Written automatically from web sources on {day}._"
    return f"{head}\n\n{course}\n\n## Sources\n\n{links}\n"


def answer_with_course(ctx: "Context") -> Response:
    """Search the subject four ways, write the course, offer to save it (CHT-16, v1.24)."""
    from src.orchestrator import handlers  # handlers imports this module lazily as well

    settings = get_settings()
    subject = subject_of(ctx.request.text, ctx.history)
    if not subject:
        return Response(route=Route.clarify, text=msg("course_what", ctx.lang))
    if not settings.TAVILY_API_KEY:
        return handlers._general_instead(ctx, "web_off", ["web_off"])
    if handlers._web_searches_today(ctx) >= settings.WEB_SEARCH_PER_DAY:
        return handlers._general_instead(ctx, "web_limit", ["web_limit"])
    ctx.step(ChatStreamStep.searching_web)
    try:
        sources = _search_all(course_queries(subject, ctx.lang))
    except WebSearchError:
        return handlers._general_instead(ctx, "web_failed", ["web_failed"])
    if not sources:
        return handlers._general_instead(ctx, "web_none", ["web_none"])
    language = "Vietnamese" if ctx.lang == "vi" else "English"
    user = f"Reply in {language}.\nSubject: {subject}\n\n{web_block(sources)}"
    llm = getattr(ctx, "hard_llm", None) or ctx.llm  # writing a whole course is a hard step
    system = load_prompt("course_from_web")
    try:
        course = handlers._tidy(llm.generate_text(system, user))
        if chapter_count(course) < MIN_CHAPTERS:
            note = "Write the course again with at least 5 chapters, each as '## Chương N: …'."
            course = handlers._tidy(llm.generate_text(system, f"{user}\n\n{note}"))
    except LLMError:
        links = "\n".join(f"- [{s.title}]({s.url})" for s in sources)
        return Response(
            route=Route.web,
            text=f"{msg('web_links_only', ctx.lang)}\n\n{links}",
            web_sources=sources,
            checks_passed=["fallback_links"],
        )
    chapters = chapter_count(course)
    markdown = _file_markdown(subject, course, sources, ctx.lang)
    payload = {
        "title": subject,
        "file_name": f"giao-trinh-{slug(subject)}.md",
        "folder": COURSE_FOLDER,
        "markdown": markdown,
        "chapters": chapters,
        "sources": [s.url for s in sources],
    }
    checks = ["web_course", "web_sources_attached", "labelled"]
    if chapters < MIN_CHAPTERS:
        checks.append("course_thin")
    return Response(
        route=Route.web,
        text=f"{msg('course_intro', ctx.lang, subject=subject, count=len(sources))}\n\n{course}",
        web_sources=sources,
        action=ActionCard(type=ActionType.course_save, payload=payload),
        checks_passed=checks,
    )
