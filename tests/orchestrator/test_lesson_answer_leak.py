"""An answer turn in a file lesson (CHT-17) is not thrown away for repeating what the lesson
already taught, and a real leak no longer says "AI unavailable" (2026-11-29 Claude test, F1)."""


from src.models.schemas import CheckQuestion, SubUnit
from src.safeguards import protocol_checks as checks

# The step, lesson text and Claude answer of case A02 (real run, recursion lecture, 2026-11-29)
STEP = SubUnit(
    title="Hàm tự gọi chính nó",
    terms=[
        {
            "term": "đệ quy",
            "definition": "kỹ thuật lập trình trong đó một hàm tự gọi chính nó",
            "page": 1,
            "chunk_id": 1,
        }
    ],
    check_questions=[
        CheckQuestion(
            question="Vì sao nói đệ quy giúp bài toán phức tạp trở nên dễ xử lý hơn?",
            expected_answer=(
                "Vì đệ quy chia bài toán phức tạp thành các bài toán con nhỏ hơn, dễ quản lý "
                "hơn, rồi giải từng bài toán con bằng chính hàm đó."
            ),
        ),
        CheckQuestion(
            question="Hãy nêu một tình huống đời thường giải bằng cách lặp lại trên phần nhỏ hơn.",
            expected_answer=(
                "Ví dụ đếm người trong hàng: mỗi người nhờ người trước đếm phần còn lại, tức là "
                "bài toán nhỏ dần cùng một dạng."
            ),
        ),
    ],
    chunk_ids=[1],
)
TAUGHT = (
    "Hãy hình dung bài toán: đếm xem có bao nhiêu người đang xếp hàng mua trà sữa. Thay vì tự "
    "đếm cả hàng dài, bạn hỏi người đứng ngay trước mình. Người đó lại hỏi tiếp người trước "
    "họ, và cứ thế. Đây là **đệ quy** [pt-recursion.md, p. 1]. Vì sao đệ quy giúp bài toán "
    "phức tạp trở nên dễ xử lý hơn?"
)
ATTEMPT = (
    "Vì nó chia bài toán lớn thành các bài toán con cùng dạng nhưng nhỏ hơn, nên mình chỉ cần "
    "giải phần nhỏ rồi ghép lại"
)
CLAUDE_ANSWER = (
    "Bạn đã nêu đúng hai điểm cốt lõi: bài toán con **cùng dạng** với bài toán gốc nhưng **nhỏ "
    "hơn**, rồi ghép kết quả các phần lại [pt-recursion.md, p. 1]. Trong ví dụ hàng trà sữa, "
    'đó là "đếm phần phía trước" rồi cộng thêm 1, mỗi người nhờ người trước trong hàng.\n\n'
    "Có một chỗ cần chính xác hơn: phần nhỏ ấy được giải **bằng chính hàm đang viết**.\n\n"
    "Bạn đã sẵn sàng sang bước tiếp theo chưa?"
)


def _rules(text: str, shown: str = "") -> list[str]:
    return checks.lesson_turn_rules(
        text, STEP, "answer", None, "vi", False, ATTEMPT, (), shown=shown
    )[0]


def test_repeating_the_lessons_own_example_is_not_a_leak() -> None:
    assert "no_leak" in _rules(CLAUDE_ANSWER)  # the bug: the taught example counted as secret
    assert "no_leak" not in _rules(CLAUDE_ANSWER, shown=TAUGHT)


def test_an_answer_the_student_has_not_seen_still_leaks() -> None:
    leak = (
        "Đúng rồi. Ví dụ đếm người trong hàng: mỗi người nhờ người trước đếm phần còn lại, tức "
        "là bài toán nhỏ dần cùng một dạng. Sẵn sàng chưa?"
    )
    assert "no_leak" in _rules(leak, shown="Đệ quy là hàm tự gọi chính nó. Bạn hiểu chưa?")
