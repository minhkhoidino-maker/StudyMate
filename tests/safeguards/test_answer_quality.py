"""Chat protocol pass table (CHT-10): the checker and the one rewrite in compose_answer."""

from src.ai.llm import LLMClient
from src.models.schemas import SearchHit
from src.orchestrator.handlers import compose_answer
from src.safeguards.answer_quality import check_answer, word_count

BEGINNER_VI = (
    "Đệ quy là khi một hàm tự gọi lại chính nó để giải bài toán nhỏ hơn. "
    "Mỗi hàm đệ quy cần một điểm dừng gọi là trường hợp cơ sở, nếu không nó sẽ chạy mãi. "
    "Ví dụ: tính giai thừa n! bằng n nhân (n-1)!, và dừng khi n bằng 1. "
    "Hãy tưởng tượng bạn mở một hộp, bên trong lại có một hộp nhỏ hơn, cho tới hộp cuối cùng.\n\n"
    "Bạn thử nói xem trường hợp cơ sở của hàm giai thừa là gì?"
)
EXAM_EN = (
    "Recursion in short:\n\n"
    "- A function calls itself on a smaller input.\n"
    "- The base case stops the calls; the recursive case moves towards it.\n"
    "- Each call adds a frame to the call stack.\n\n"
    "Exam tip: always state the base case first; a missing one causes a stack overflow."
)


def test_good_answers_pass_their_level() -> None:
    assert check_answer(BEGINNER_VI, "beginner", "vi", has_sources=False) == []
    assert check_answer(EXAM_EN, "exam_ready", "en", has_sources=False) == []
    assert check_answer(EXAM_EN, "normal", "en", has_sources=False) == ["length", "check_question"]


def test_each_level_has_its_own_required_rules() -> None:
    plain = "Recursion means a function calls itself. " * 12
    assert set(check_answer(plain, "beginner", "en", False)) == {"example", "check_question"}
    assert set(check_answer(plain, "normal", "en", False)) == {"structure", "check_question"}
    assert set(check_answer(plain, "exam_ready", "en", False)) == {"key_points", "exam_tip"}


def test_common_rules() -> None:
    assert check_answer("   ", "normal", "en", False) == ["not_empty"]
    assert "no_html" in check_answer(EXAM_EN + "<br>more", "exam_ready", "en", False)
    assert "language" in check_answer(EXAM_EN, "exam_ready", "vi", False)
    assert "length" in check_answer("Too short.", "normal", "en", False)
    assert "citation" in check_answer(EXAM_EN, "exam_ready", "en", has_sources=True)
    cited = EXAM_EN.replace("on a smaller input.", "on a smaller input [pt-recursion.md, p. 1].")
    assert "citation" not in check_answer(cited, "exam_ready", "en", has_sources=True)


def test_html_inside_code_blocks_is_allowed_and_code_does_not_count_as_words() -> None:
    with_code = EXAM_EN + "\n\n```html\n<br>\n" + "token " * 400 + "\n```"
    assert check_answer(with_code, "exam_ready", "en", False) == []
    assert word_count(with_code) == word_count(EXAM_EN)


class Scripted(LLMClient):
    """Returns the given answers in order and records the prompts it was sent."""

    name = "scripted"

    def __init__(self, answers: list[str]) -> None:
        super().__init__()
        self.answers = answers
        self.prompts: list[str] = []

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        self.prompts.append(user)
        return self.answers.pop(0)


def test_failing_answer_is_rewritten_once_with_the_failed_rules_named() -> None:
    llm = Scripted(["Recursion means a function calls itself. " * 12, EXAM_EN])
    text, checks = compose_answer(llm, "Revise recursion", "exam_ready", "en", [])
    assert text == EXAM_EN.strip()
    assert "protocol" in checks
    assert llm.calls == 2
    assert "key_points" in llm.prompts[1] and "exam_tip" in llm.prompts[1]


def test_worse_rewrite_is_dropped_and_protocol_not_claimed() -> None:
    first = "Recursion means a function calls itself. " * 12  # fails 2 rules
    llm = Scripted([first, "x"])  # the rewrite fails more
    text, checks = compose_answer(llm, "Revise recursion", "exam_ready", "en", [])
    assert text == first.strip()
    assert "protocol" not in checks


def test_passing_answer_needs_no_rewrite_and_full_width_brackets_are_tidied() -> None:
    hit = SearchHit(chunk_id=1, file_id=1, file_name="pt.md", page=1, snippet="x", score=0.9)
    answer = EXAM_EN.replace("smaller input.", "smaller input【pt.md, p. 1】.")
    llm = Scripted([answer])
    text, checks = compose_answer(llm, "Revise recursion", "exam_ready", "en", [hit])
    assert "[pt.md, p. 1]" in text and "【" not in text
    assert checks == ["grounded", "sources_attached", "protocol"]
    assert llm.calls == 1


def test_br_tags_from_the_model_are_tidied_like_the_chat_page_does() -> None:
    table = "| Step | What |\n|---|---|\n| 1 | set low<br>set high |"
    llm = Scripted([EXAM_EN + "\n\n" + table + "\nline<br/>next"])
    text, checks = compose_answer(llm, "Revise", "exam_ready", "en", [])
    assert "| 1 | set low; set high |" in text and "line  \nnext" in text
    assert "<br" not in text and "protocol" in checks


def test_old_behaviour_switch_skips_the_protocol() -> None:
    llm = Scripted(["anything"])
    text, checks = compose_answer(llm, "q", "beginner", "en", [], protocol=False)
    assert (text, checks) == ("anything", ["labelled"])


def test_a_citation_after_the_check_question_still_counts() -> None:
    answer = BEGINNER_VI.replace("là gì?", "là gì? [pt-recursion.md, p. 1]")
    assert answer.endswith("[pt-recursion.md, p. 1]")
    assert check_answer(answer, "beginner", "vi", has_sources=True) == []
