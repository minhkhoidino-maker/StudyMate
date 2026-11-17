"""Pure checks and scores added with IDEA-002: rewording, source sentence, marks, topic levels."""

import pytest

from src.exams import mastery
from src.exams.checks import best_sentence, reword_problem
from src.exams.fallback import build_questions
from src.exams.grading import best_streak, certainty_matrix, counted, lives_left
from src.models.schemas import Answer, QuestionType

MC = QuestionType.multiple_choice
TF = QuestionType.true_false
FILL = QuestionType.fill_blank
ORIGINAL = "Which structure stores each recursive call frame during recursion?"


def answer(credit: float, sure: bool | None = None, reported: bool = False, qid: int = 1) -> Answer:
    return Answer(
        question_id=qid,
        answer="x",
        correct=credit == 1,
        credit=credit,
        sure=sure,
        reported=reported,
    )


# --- reword_problem (EXM-18) ---


def test_reword_accepts_a_real_rewording():
    new = "During recursion, each recursive call frame is stored in which structure?"
    assert reword_problem(ORIGINAL, new, MC, "The stack") is None


@pytest.mark.parametrize(
    ("new", "problem"),
    [
        ("", "not reworded"),
        ("which structure stores each recursive call frame during recursion", "not reworded"),
        ("Recursion?", "length changed too much"),
        ("Which structure stores each of the 3 recursive call frames in recursion?", "numbers"),
        ("What do functions use when they run many times in a program?", "key words lost"),
        ("Which structure does not store each recursive call frame in recursion?", "negation"),
        ("Is the stack the structure that stores each recursive call frame?", "answer leaked"),
    ],
)
def test_reword_refuses_a_changed_question(new: str, problem: str):
    assert problem in (reword_problem(ORIGINAL, new, MC, "The stack") or "")


def test_reword_keeps_the_blank_and_the_numbers():
    original = "Binary search halves ___ items in at most 7 steps for 100 items."
    assert reword_problem(original, "In at most 7 steps for 100 items it halves them.", FILL, "x")
    kept = "For 100 items, binary search halves ___ items in at most 7 steps."
    assert reword_problem(original, kept, FILL, "the remaining") is None


def test_reword_true_false_may_mention_the_answer_word():
    # "true" / "false" is not something a statement can give away
    original = "Every recursion needs a base case to stop."
    new = "To stop, every recursion needs a base case, which is true of each recursion."
    assert reword_problem(original, new, TF, "true") is None


def test_reword_reads_vietnamese_negation():
    original = "Đệ quy luôn cần một trường hợp cơ sở để dừng lại."
    flipped = "Đệ quy không cần một trường hợp cơ sở để dừng lại."
    assert "negation" in (reword_problem(original, flipped, TF, "true") or "")


# --- best_sentence (EXM-21) ---

PASSAGE = (
    "Recursion is a technique where a function calls itself. Every recursion needs a base case "
    "to stop. The stack stores each recursive call frame.\nIteration can replace recursion."
)


def test_best_sentence_follows_the_answer():
    assert best_sentence(PASSAGE, "What stores each call frame?", "The stack") == (
        "The stack stores each recursive call frame."
    )
    assert best_sentence(PASSAGE, "What does every recursion need to stop?", "a base case") == (
        "Every recursion needs a base case to stop."
    )


def test_best_sentence_falls_back_to_the_start():
    assert best_sentence(PASSAGE, "zzz", "qqq").startswith("Recursion is a technique")
    assert len(best_sentence("word " * 200, "zzz", "qqq")) <= 300


# --- marks, streak, lives (EXM-17, EXM-19, EXM-23) ---


def test_certainty_matrix_counts_each_cell_and_skips_reported():
    answers = [
        answer(1, sure=True),
        answer(0, sure=True),
        answer(0.5, sure=True),  # half credit is not "right"
        answer(1, sure=False),
        answer(0, sure=False),
        answer(1),
        answer(0, sure=True, reported=True),
    ]
    matrix = certainty_matrix(answers)
    assert (matrix.sure_right, matrix.sure_wrong) == (1, 2)
    assert (matrix.guess_right, matrix.guess_wrong, matrix.unmarked) == (1, 1, 1)
    assert len(counted(answers)) == 6


def test_best_streak_and_lives():
    run = [answer(1), answer(1), answer(0), answer(1), answer(1), answer(1), answer(0.5)]
    assert best_streak(run) == 3
    assert best_streak([]) == 0
    assert lives_left(run, 3) == 2  # half credit costs no life
    assert lives_left([answer(0)] * 5, 3) == 0
    assert lives_left([answer(0), answer(0, reported=True)], 3) == 2  # reported: no life lost


# --- topic levels and the weak-topic order (EXM-20, PRG-05) ---


def test_topic_levels_use_only_the_latest_answers():
    history = [("Loops", 0.0)] * 10 + [("loops", 1.0)] * 10 + [("Trees", 0.5)]
    levels = mastery.topic_levels(history)
    assert levels["loops"] == (10.0, 10)  # the ten old wrong answers no longer count
    assert mastery.level(levels["trees"]) == 0.5
    assert mastery.weak_topics(levels) == ["trees"]


def test_topic_key_joins_spellings():
    assert mastery.topic_key("  Đệ   Quy ") == mastery.topic_key("de quy")
    assert mastery.topic_key("") == "general"


def test_review_order_puts_misconceptions_first():
    questions = [(1, "a"), (2, "a"), (3, "a"), (4, "a"), (5, "b")]
    last = {
        1: (1.0, True, 9),  # right
        2: (0.0, False, 8),  # wrong, guessed
        3: (0.0, True, 7),  # wrong and sure: misconception
        5: (0.0, None, 1),  # wrong, in a weaker topic
    }
    levels = {"a": (5.0, 10), "b": (1.0, 10)}
    assert mastery.review_order(questions, last, levels) == [3, 5, 2, 4, 1]


# --- fallback topics (EXM-08) ---


def test_fallback_gives_each_passage_its_own_topic():
    loops = (
        "A while loop repeats a block while its condition holds. A for loop repeats a block "
        "for each item. Every loop needs a condition that ends the loop one day."
    )
    trees = (
        "A binary tree gives every node at most two children. A tree without children is a "
        "leaf of the tree. The height of a tree is its longest path from root to leaf."
    )
    questions = build_questions([(1, loops), (2, trees)], 6, [QuestionType.fill_blank])
    topics = {q.source_chunk_id: q.topic for q in questions}
    assert len(topics) == 2 and topics[1] != topics[2]


def test_fallback_skips_headings_and_uses_vietnamese_phrases():
    """A heading such as "Chương 2 - Biểu diễn số" is never a question, and an answer is a whole
    phrase ("hệ thống"), never one syllable ("chương", "thống")."""
    text = (
        "1. Chuyển đổi số (chương 2) - Biểu diễn số nguyên có dấu (thuận - nghịch)\n"
        "Hệ thống số nhị phân dùng hai chữ số 0 và 1 để biểu diễn mọi giá trị trong máy tính.\n"
        "Số nguyên có dấu thường được biểu diễn bằng mã bù hai trong hệ thống số nhị phân.\n"
        "Mã bù hai giúp phép cộng và phép trừ dùng chung một mạch cộng trong máy tính.\n"
        "Hệ thống số thập lục phân giúp viết gọn các dãy bit dài của hệ thống số nhị phân.\n"
        "Mã bù hai của một số âm được tính bằng cách đảo bit rồi cộng thêm một."
    )
    questions = build_questions([(1, text)], 5, [QuestionType.fill_blank])
    assert questions
    for q in questions:
        assert "chương" not in q.text.lower()
        assert " " in q.correct_answer.strip()  # a phrase, not a lone syllable
        assert q.correct_answer.casefold() not in {"chương", "thống", "trình", "thiết"}
