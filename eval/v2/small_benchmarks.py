"""Small benchmarks of the algorithms built in WP12–WP20 (v2 WP21): A02, A06, A12, A14, A19, A22,
A23. Usage: python -m eval.v2.small_benchmarks     (no AI, no network, no database)

Every data set here is small and invented by hand or simulated, and each section says how. The
report is written to eval/v2/reports/small_benchmarks.md; never edit its numbers by hand.
"""

import random
import statistics
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.books import organize, task_link
from src.lecture import pattern
from src.models.schemas import CardState, SearchHit
from src.notifications import timing
from src.practice import fsrs, picker
from src.progress import study_time
from src.retrieval import assets as asset_search

OUT = Path(__file__).parent / "reports" / "small_benchmarks.md"

# A small Book about recursion and sorting, with the arrows a student would draw (hand-labelled).
NOTES = [
    (1, "Recursion", "Recursion is a function calling itself. A base case stops the recursion."),
    (2, "Base case", "Base case is the input where a recursive function returns directly."),
    (3, "Factorial", "Example of recursion: factorial of n uses recursion with a base case."),
    (4, "Merge sort", "Merge sort splits the array, sorts each half by recursion, merges."),
    (5, "Quick sort", "Quick sort picks a pivot, partitions, sorts parts by recursion."),
    (6, "Big O", "Big O is the growth of running time. Merge sort is n log n in big O."),
    (7, "Stack", "A stack keeps the calls of a recursion; each call is pushed and popped."),
    (8, "Matrix", "A matrix has rows and columns; a matrix product needs matching sizes."),
]
TRUE_ARROWS = {
    frozenset(p) for p in [(1, 2), (1, 3), (1, 4), (1, 5), (1, 7), (4, 5), (4, 6), (2, 3)]
}


def a02() -> list[str]:
    items = [(i, t, body, (), i, 0.5) for i, t, body in NOTES]
    sims = organize.similarities(items)
    found = {frozenset((a, b)) for a, b, *_ in organize.suggest_arrows(items, sims, set())}
    hit = found & TRUE_ARROWS
    precision = len(hit) / len(found) if found else 0.0
    recall = len(hit) / len(TRUE_ARROWS)
    groups = organize.clusters(items, sims)
    edges = [tuple(sorted(e)) for e in found]
    positions, how = organize.layout(items, edges)
    numbers = organize.quality(positions, edges)
    return [
        "## A02 Organize — suggested arrows",
        "Data: one hand-made Book of 8 notes (recursion, sorting, Big O, stack, one unrelated "
        f"matrix note) and the {len(TRUE_ARROWS)} arrows a student would draw.",
        "",
        "| Suggested | Correct | Precision | Recall | Groups | Layout | Overlaps | Crossings |",
        "|---|---|---|---|---|---|---|---|",
        f"| {len(found)} | {len(hit)} | {precision:.2f} | {recall:.2f} | {len(groups)} | {how} | "
        f"{numbers['overlaps']} | {numbers['crossings']} |",
        "",
        "Limitations: word overlap only — two notes about one idea in different words are not "
        'joined; at most 3 arrows per note, so a hub note ("Recursion") loses arrows.',
    ]


# Task sentences with the Book they are about (hand-labelled; None = none of them).
BOOKS = [(1, "Cấu trúc dữ liệu"), (2, "Giải tích"), (3, "Lập trình hướng đối tượng")]
ASSETS = [
    (10, 1, "Chương 1: Danh sách liên kết", "danh sách liên kết con trỏ nút"),
    (11, 1, "Chương 2: Cây nhị phân", "cây nhị phân duyệt cây"),
    (20, 2, "Chương 3: Đạo hàm", "đạo hàm giới hạn"),
    (21, 2, "Chương 4: Tích phân", "tích phân nguyên hàm"),
    (30, 3, "Bài 1: Lớp và đối tượng", "lớp đối tượng thuộc tính phương thức"),
    (31, 3, "Bài 2: Kế thừa", "kế thừa đa hình lớp cha"),
]
TASKS = [
    ("Làm bài tập cây nhị phân", 1), ("Ôn cấu trúc dữ liệu chương 2", 1),
    ("Bài tập đạo hàm", 2), ("Ôn tích phân cho giữa kỳ", 2), ("Nộp lab kế thừa", 3),
    ("Đọc lại bài 1 lớp và đối tượng", 3), ("Homework on linked lists con trỏ", 1),
    ("Học bài", None), ("Làm bài tập", None), ("Đi chợ mua đồ", None),
    ("Ôn giải tích", 2), ("Lab đa hình", 3),
]  # fmt: skip


def a06() -> list[str]:
    right = wrong = unlinked_ok = unlinked_missed = 0
    for text, truth in TASKS:
        book, _, _ = task_link.decide(text, BOOKS, ASSETS)
        if truth is None:
            unlinked_ok += book is None
            wrong += book is not None
        elif book == truth:
            right += 1
        elif book is None:
            unlinked_missed += 1
        else:
            wrong += 1
    named = sum(1 for _, t in TASKS if t is not None)
    return [
        "## A06 Task ↔ Book link",
        f"Data: {len(TASKS)} hand-written task sentences (VI/EN), {named} about one of 3 Books, "
        f"{len(TASKS) - named} about none.",
        "",
        "| Linked right | Linked wrong | Left unlinked (should link) | Rightly unlinked |",
        "|---|---|---|---|",
        f"| {right} / {named} | {wrong} | {unlinked_missed} | {unlinked_ok} / "
        f"{len(TASKS) - named} |",
        "",
        'Limitations: short sentences ("Học bài") carry nothing to link; a task whose words '
        "appear in no note stays unlinked until a note with them is added (the retry).",
    ]


def a12() -> list[str]:
    rng = random.Random(4)
    kept = total = 0
    broken_cycles = 0
    for _ in range(200):
        n = rng.randint(5, 12)
        items = [(i, 1, f"A{i}", "", i, rng.random(), 15, "text", rng.random() < 0.2)
                 for i in range(n)]  # fmt: skip
        arrows = [(a, b, rng.random()) for a in range(n) for b in range(n)
                  if a < b and rng.random() < 0.15]  # fmt: skip
        if rng.random() < 0.3 and arrows:  # add a cycle
            a, b, _ = arrows[0]
            arrows.append((b, a, 0.1))
        order, broken = pattern.order(items, arrows)
        place = {v: i for i, v in enumerate(order)}
        live = [x for x in arrows if x not in broken]
        kept += sum(place[a] < place[b] for a, b, _ in live)
        total += len(live)
        broken_cycles += len(broken)
    return [
        "## A12 Lecture order",
        "Data: 200 simulated Books of 5–12 assets with random prerequisite arrows, 30 % with a "
        "cycle added.",
        "",
        "| Arrows kept in order | Arrows broken to end a cycle |",
        "|---|---|",
        f"| {kept} / {total} | {broken_cycles} |",
        "",
        "Limitations: this checks the rule (prerequisites first), not whether students learn "
        "better with the order; units, lessons and gap filling are not measured here.",
    ]


def a14() -> list[str]:
    """Simulated learners: does FSRS spend reviews on cards that would be forgotten?"""
    rng = random.Random(7)
    now = datetime(2026, 12, 1, tzinfo=UTC)
    results = {}
    for policy in ("fsrs", "every 2 days"):
        reviews = remembered = 0
        for _ in range(100):
            true_stability = rng.uniform(1, 30)  # days this learner keeps the card
            state, s, d, last = CardState.new, 0.0, 0.0, None
            due = now
            day = now
            for _step in range(60):
                day += timedelta(days=1)
                if policy == "fsrs" and day < due:
                    continue
                if policy == "every 2 days" and (day - now).days % 2:
                    continue
                days = (day - last).days if last else 0
                p = (1 + 19 / 81 * days / true_stability) ** -0.5 if last else 0.6
                ok = rng.random() < p
                reviews += 1
                remembered += ok
                true_stability *= 1.6 if ok else 0.7
                if policy == "fsrs":
                    state, s, d, due = fsrs.review(state, s, d, last, day, 3 if ok else 1)
                last = day
        results[policy] = (reviews, remembered / reviews)
    pick = picker.pick([(i, i % 3, rng.random(), None, 0.75, False) for i in range(40)], 15, seed=1)
    courses = Counter(i % 3 for i in pick)
    return [
        "## A14 Quiz game — FSRS spacing and the picker",
        "Data: 100 simulated learners per policy, 60 days, one card each, invented forgetting "
        "(power law, stability grows after a right answer).",
        "",
        "| Policy | Reviews | Recalled at review |",
        "|---|---|---|",
        *[f"| {k} | {v[0]} | {v[1]:.2f} |" for k, v in results.items()],
        "",
        f"Picker: a session of 15 from 40 questions of 3 Courses took {dict(courses)} per Course.",
        "",
        "Limitations: the simulated memory is invented, not fitted to students; the default "
        "FSRS-4.5 weights are not tuned on StudyMate answers.",
    ]


def a19() -> list[str]:
    same = "merge sort splits the array in halves"
    hits = [
        SearchHit(file_id=None, file_name="a", page=0, chunk_id=1, score=0.9, snippet=same),
        SearchHit(file_id=None, file_name="b", page=0, chunk_id=2, score=0.88, snippet=same),
        SearchHit(file_id=None, file_name="c", page=0, chunk_id=3, score=0.86, snippet=same),
        SearchHit(file_id=None, file_name="d", page=0, chunk_id=4, score=0.7,
                  snippet="merge needs extra memory for the halves"),
        SearchHit(file_id=None, file_name="e", page=0, chunk_id=5, score=0.6,
                  snippet="the running time is n log n"),
    ]  # fmt: skip
    plain = [h.chunk_id for h in sorted(hits, key=lambda h: -h.score)[:3]]
    mmr = [h.chunk_id for h in asset_search.mmr(hits, 3)]
    distinct = lambda ids: len({next(h.snippet for h in hits if h.chunk_id == i) for i in ids})  # noqa: E731
    return [
        "## A19 Asset search — MMR",
        "Data: 5 hand-made passages, 3 of them the same sentence (a copied note).",
        "",
        "| Ranking | Top 3 | Different passages in the top 3 |",
        "|---|---|---|",
        f"| by score | {plain} | {distinct(plain)} |",
        f"| MMR (λ 0.7) | {mmr} | {distinct(mmr)} |",
        "",
        "Limitations: keyword search only with the stub (no embeddings); λ is the answer sheet's "
        "starting value; no student questions were labelled yet.",
    ]


def a22() -> list[str]:
    t0 = datetime(2026, 12, 10, 8, tzinfo=UTC)
    m = timedelta(minutes=1)
    cases = [
        ("timer inside an exam", [(t0, t0 + 60 * m, True, 1), (t0 + 10 * m, t0 + 40 * m, True, 1)],
         60),
        ("mission next to a timer", [(t0, t0 + 30 * m, True, 1), (t0 + 30 * m, t0 + 60 * m,
                                     False, 1)], 60),
        ("two missions overlapping", [(t0, t0 + 45 * m, False, 1), (t0 + 30 * m, t0 + 60 * m,
                                      False, 2)], 60),
    ]  # fmt: skip
    rows = []
    for name, events, truth in cases:
        total, measured, _ = study_time.count(events)
        rows.append(f"| {name} | {truth} | {total:.0f} | {measured:.0f} |")
    capped = study_time.session_intervals(t0, t0 + 240 * m)
    cut = study_time.session_intervals(t0, t0 + 30 * m, [t0 + 5 * m, t0 + 25 * m, t0 + 30 * m])
    return [
        "## A22 Study time",
        "Data: hand-made cases with a known answer.",
        "",
        "| Case | True minutes | Counted | Measured |",
        "|---|---|---|---|",
        *rows,
        "",
        f"A 4-hour exam counts {sum((b - a for a, b in capped), timedelta()).seconds // 60} min "
        f"(cap 180); a 20-min gap without answers leaves "
        f"{sum((b - a for a, b in cut), timedelta()).seconds // 60} min of 30.",
        "",
        "Limitations: no diary of real study time to compare with yet; study away from the app "
        "is only seen when the focus timer runs.",
    ]


def a23() -> list[str]:
    """A simulated student opens reminders most at 20:00: does Thompson sampling find it?"""
    rng = random.Random(3)
    open_rate = {h: 0.15 for h in range(7, 22)} | {20: 0.6, 13: 0.3}
    stats: dict[int, list] = {}
    picks = []
    for _day in range(60):
        hour = timing.pick_hour(stats, list(open_rate), rng)
        picks.append(hour)
        opened = rng.random() < open_rate[hour]
        stats.setdefault(hour, [0, 0])[0 if opened else 1] += 1
    last = Counter(picks[-20:])
    fixed = statistics.mean(open_rate[h] for h in open_rate)
    got = statistics.mean(open_rate[h] for h in picks)
    return [
        "## A23 Notification timing",
        "Data: one simulated student, 60 days, who opens reminders 60 % of the time at 20:00, "
        "30 % at 13:00 and 15 % at other hours.",
        "",
        "| Policy | Expected open rate |",
        "|---|---|",
        f"| random hour of the window | {fixed:.2f} |",
        f"| Thompson sampling (60 days) | {got:.2f} |",
        "",
        f"Hours chosen in the last 20 days: {dict(last)}.",
        "",
        "Limitations: one invented student; with few reminders a day the belief learns slowly.",
    ]


def main() -> None:
    """Run every section and write the report."""
    sections = [a02(), a06(), a12(), a14(), a19(), a22(), a23()]
    text = "\n\n".join("\n".join(s) for s in sections)
    head = (
        "# Small benchmarks (v2 WP21)\n\nRun: `python -m eval.v2.small_benchmarks` (no AI). "
        "Every data set below is small and invented or simulated; the section says which.\n\n"
    )
    OUT.write_text(head + text + "\n", encoding="utf-8")
    print(head + text)


if __name__ == "__main__":
    main()
