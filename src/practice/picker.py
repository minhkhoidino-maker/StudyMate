"""Which question comes next in the Quiz game (A14, v2 WP15). Pure.

score = 0.4 × weakness of the topic + 0.3 × chance to have forgotten it (FSRS) + 0.2 × fit to a
75 % chance of success (Elo, A08) + 0.1 × never seen. Questions seen in the last 10 turns are left
out; with probability 0.15 one of the top 5 is taken at random; in "all Books" mode the same
Course does not come twice in a row when another one can. Spec: docs/v2/04 Algorithms/A14.
"""

import random

W_WEAK, W_DUE, W_FIT, W_NEW = 0.4, 0.3, 0.2, 0.1
TARGET_SUCCESS = 0.75
NO_REPEAT = 10
EXPLORE = 0.15
TOP = 5
UNKNOWN_RECALL = 0.5  # a question never reviewed

# A candidate: (question_id, course_id, mastery 0–1, recall 0–1 or None, expected success, seen)
Candidate = tuple[int, int, float, float | None, float, bool]


def score(candidate: Candidate) -> float:
    """How much a question is worth asking now (A14 step 1)."""
    _, _, mastery, recall, expected, seen = candidate
    forgotten = 1 - (UNKNOWN_RECALL if recall is None else recall)
    fit = 1 - abs(expected - TARGET_SUCCESS)
    return W_WEAK * (1 - mastery) + W_DUE * forgotten + W_FIT * fit + W_NEW * (not seen)


def pick(
    candidates: list[Candidate],
    count: int,
    recent: list[int] | None = None,
    seed: int = 0,
    mix_courses: bool = True,
) -> list[int]:
    """Up to `count` questions, best first, with a little randomness and mixed Courses (A14
    step 2). A pool smaller than `count` gives a shorter session."""
    rng = random.Random(seed)
    banned = set((recent or [])[-NO_REPEAT:])
    left = sorted((c for c in candidates if c[0] not in banned), key=lambda c: (-score(c), c[0]))
    chosen: list[Candidate] = []
    while left and len(chosen) < count:
        pool = left
        if mix_courses and chosen:
            other = [c for c in left if c[1] != chosen[-1][1]]
            pool = other or left
        top = pool[:TOP]
        one = rng.choice(top) if rng.random() < EXPLORE else top[0]
        chosen.append(one)
        left.remove(one)
    return [c[0] for c in chosen]
