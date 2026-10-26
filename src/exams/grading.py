"""Deterministic grading for multiple choice, true/false and fill-in (EXM-08). No AI."""

import unicodedata

from src.models.schemas import Answer, Question, QuestionType, TopicScore


def normalize(text: str) -> str:
    """Normalize text for grading comparison (EXM-08)."""
    text = text.strip().casefold().replace("đ", "d")
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return " ".join(text.split())


def grade_objective(question: Question, answer: str) -> float:
    """Grade objective question (EXM-08)."""
    answer = answer.strip()
    if not answer:
        return 0.0
    if question.type in (QuestionType.multiple_choice, QuestionType.true_false):
        return 1.0 if normalize(answer) == normalize(question.correct_answer) else 0.0
    if question.type == QuestionType.fill_blank:
        alternatives = [normalize(a) for a in question.correct_answer.split("|")]
        return 1.0 if normalize(answer) in alternatives else 0.0
    if question.type == QuestionType.short_answer:
        raise ValueError("short answers are graded by the LLM")
    return 0.0


def score_percent(answers: list[Answer], total_questions: int) -> float:
    """Calculate the score as a percentage (EXM-08)."""
    if total_questions == 0:
        return 0.0
    total_score = sum(answer.credit for answer in answers)
    return round((total_score / total_questions) * 100, 1)


def topic_scores(questions: list[Question], answers: list[Answer]) -> list[TopicScore]:
    """Group answers by topic and calculate topic scores (EXM-08)."""
    answer_map: dict[int, float] = {answer.question_id: answer.credit for answer in answers}
    topic_data: dict[str, dict[str, float]] = {}

    for question in questions:
        topic = question.topic or "General"
        credit = answer_map.get(question.id, 0.0)
        if topic not in topic_data:
            topic_data[topic] = {"correct": 0.0, "total": 0}
        topic_data[topic]["correct"] += credit
        topic_data[topic]["total"] += 1

    return [
        TopicScore(topic=topic, correct=data["correct"], total=data["total"])
        for topic, data in sorted(topic_data.items())
    ]
