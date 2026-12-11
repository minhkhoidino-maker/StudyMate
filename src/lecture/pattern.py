"""The lecture pattern (A12, v2 WP14). Pure functions only.

From the assets of one or several Books: an order (prerequisites first, then easy before hard,
weak topics earlier, then file order; cycles broken at the weakest arrow), units from the A02
groups, lessons of 20–60 measured minutes, and the gaps (concepts used but never explained, units
without practice). Spec: docs/v2/04 Algorithms/A12 Lecture pattern.md.
"""

from collections import Counter

from src.books import organize

MAX_UNIT_MIN = 180  # a bigger unit is split
LESSON_MIN, LESSON_MAX = 20, 60  # lesson size in measured minutes
UNIT_QUIZ_N = 5
UNIT_PASS = 0.7
REUSE_MIN_SIM = 0.5  # similarity to reuse an asset of another Book for a gap
MAX_GAPS = 5
GAP_MIN_USES = 2  # a concept is a gap when this many assets use it and none explains it
GAP_MIN_TIMES = 3  # … and it is said this often in all (one-off words are no concepts)
PRACTICE = {"quiz", "flashcard"}

# One asset: (id, book_id, title, text, order, difficulty, minutes, format, weak)
Item = tuple[int, int, str, str, int, float, float, str, bool]
# A prerequisite arrow: (from, to, confidence)
Arrow = tuple[int, int, float]


def _key(item: Item) -> tuple:
    """Tie-break: easier first, weak topics earlier, then the file order (A12 step 2)."""
    return (round(item[5], 2), not item[8], item[4], item[0])


def order(items: list[Item], arrows: list[Arrow]) -> tuple[list[int], list[Arrow]]:
    """Topological order of the prerequisite arrows with the tie-breaks; when every asset left
    still waits for another, the weakest arrow among them is dropped. Returns the order and the
    arrows that were broken."""
    info = {item[0]: item for item in items}
    live = [a for a in arrows if a[0] in info and a[1] in info and a[0] != a[1]]
    done: list[int] = []
    broken: list[Arrow] = []
    left = set(info)
    while left:
        waiting = {b for a, b, _ in live if a in left and b in left}
        ready = sorted((v for v in left if v not in waiting), key=lambda v: _key(info[v]))
        if not ready:
            inside = [arrow for arrow in live if arrow[0] in left and arrow[1] in left]
            weakest = min(inside, key=lambda arrow: (arrow[2], arrow[0], arrow[1]))
            live.remove(weakest)
            broken.append(weakest)
            continue
        done.append(ready[0])
        left.discard(ready[0])
    return done, broken


def units(
    sequence: list[int], groups: list[list[int]], minutes: dict[int, float]
) -> list[list[int]]:
    """Units in lecture order: a new unit starts where the A02 group changes; an asset of no group
    joins the unit before it; a unit over MAX_UNIT_MIN is split (A12 units, step 1)."""
    group_of = {a: n for n, group in enumerate(groups) for a in group}
    found: list[list[int]] = []
    current_group: int | None = None
    for asset in sequence:
        group = group_of.get(asset)
        size = sum(minutes.get(a, 0) for a in found[-1]) if found else 0
        new = not found or (group is not None and group != current_group)
        if found and not new and size + minutes.get(asset, 0) > MAX_UNIT_MIN:
            new = True
        if new:
            found.append([asset])
        else:
            found[-1].append(asset)
        if group is not None:
            current_group = group
    return found


def lessons(unit: list[int], minutes: dict[int, float]) -> list[list[int]]:
    """Consecutive assets of a unit, grouped until LESSON_MIN–LESSON_MAX measured minutes (A12
    units, step 2). One asset longer than LESSON_MAX is a lesson on its own."""
    found: list[list[int]] = []
    total = 0.0
    for asset in unit:
        size = minutes.get(asset, 0)
        if found and (total < LESSON_MIN or total + size <= LESSON_MAX):
            found[-1].append(asset)
            total += size
        else:
            found.append([asset])
            total = size
    return found


def concept_gaps(items: list[Item]) -> list[str]:
    """Concepts several assets use but none explains: key terms of at least GAP_MIN_USES assets,
    said at least GAP_MIN_TIMES times in all, that no asset defines or has as its title (A12
    step 4). The most used first."""
    defined: set[str] = set()
    uses: Counter[str] = Counter()
    said: Counter[str] = Counter()
    for item in items:
        defined |= organize.defined_terms(item[3])
        defined.add(" ".join(organize._words(item[2])))
        uses.update(set(organize.key_terms(f"{item[2]} {item[3]}")))
        said.update(organize._words(f"{item[2]} {item[3]}"))
    gaps = [
        term
        for term in sorted(uses, key=lambda t: (-said[t], t))
        if uses[term] >= GAP_MIN_USES
        and said[term] >= GAP_MIN_TIMES
        and not any(term == d or term in d.split() for d in defined if d)
    ]
    return gaps[:MAX_GAPS]


def practice_gaps(unit_formats: list[list[str]]) -> list[int]:
    """Units (by index) without a quiz or flash card asset: the unit quiz is their practice."""
    return [n for n, formats in enumerate(unit_formats) if not PRACTICE & set(formats)]


def confidence(items: list[Item], arrows: list[Arrow], reused: int, written: int) -> float:
    """Share of the lecture made of the student's own assets × share of strong prerequisite
    arrows (A12 confidence)."""
    own = len(items) - written
    share = own / len(items) if items else 0.0
    strong = [a for a in arrows if a[2] >= organize.EDGE_MIN]
    sure = len(strong) / len(arrows) if arrows else 1.0
    return round(max(0.0, min(1.0, share * sure)), 3)
