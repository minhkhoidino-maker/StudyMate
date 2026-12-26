"""Organize a Book's whiteboard: key terms, related assets, suggested arrows, groups and a layout
with Undo (A02, v2 WP13).

The pure part works on (id, title, text, headings, order, difficulty) tuples; the database part
adds the suggested arrows directly (`by` = algorithm), saves the new positions and keeps the old
board for Undo. The student's own arrows are never removed and count as strength 1.
Spec: docs/v2/04 Algorithms/A02 Organize and connect.md.
"""

import math
import re
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, load_prompt
from src.core import jobs
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    AssetLink,
    BoardCluster,
    BoardPosition,
    BoardState,
    BookGraph,
    ChangedBy,
    GraphNode,
    LinkKind,
    OrganizeProposal,
    OrganizeResult,
    RelatedAsset,
)
from src.models.tables import AssetLinkRow, AssetRow, BookRow, RefereeLogRow, UserRow
from src.referee import review
from src.referee.service import input_hash
from src.retrieval.search import STOPWORDS, _fold

EDGE_MIN = 0.25  # similarity needed to suggest an arrow
CLUSTER_MIN = 0.4  # similarity to put two assets in one group
MAX_EDGES_PER_ASSET = 3  # no "hairball"
CYCLE_SHARE_FOR_LAYERED = 0.35  # keep layered layout unless heavily cyclic
NODE_W, NODE_H = 224.0, 152.0
NODE_GAP, LAYER_GAP = 84.0, 104.0
MARGIN_X, MARGIN_Y = 48.0, 48.0
ISOLATED_COLS = 4
KEY_TERMS = 8
FORCE_STEPS = 120
MAX_ASSETS = 300
MAX_TEXT = 8000
_WORD = re.compile(r"\w+")
_EXAMPLE = re.compile(r"^\s*(?:vi du|example|e\.g\.|vd)\b")
# Lines that look like "X: …" but define nothing: "Ví dụ:", "Nguyên lý 1:", "Syntax:" (folded)
GENERIC_TERMS = {
    "vi du", "nguyen ly", "luu y", "chu y", "ghi chu", "bai tap", "dap an", "loi giai", "cau hoi",
    "dinh nghia", "khai niem", "tom tat", "ket luan", "muc tieu", "noi dung", "phan loai",
    "dac diem", "gia dinh", "y nghia", "vai tro", "cong thuc", "cach lam", "buoc", "nhan xet",
    "example", "examples", "note", "notes", "practice", "exercise", "exercises", "answer",
    "question", "solution", "definition", "concept", "concepts", "summary", "conclusion",
    "syntax", "usage", "classification", "rule", "rules", "step", "steps", "goal", "goals",
}  # fmt: skip
MIN_TERM_CHARS = 4  # a one-word term this short ("ai", "con") is no defined term
_DEFINES = re.compile(
    r"(?:^|\n|[.!?]\s)\s*(?:\*\*)?([^\n.:*]{2,40}?)(?:\*\*)?\s*"
    r"(?:\s(?:la|is|are|means|nghia la)\s|:\s)"
)

# One asset for the pure part: (id, title, text, headings, order, difficulty)
Item = tuple[int, str, str, tuple[str, ...], int, float]
# A suggested arrow: (from, to, kind, label, strength)
Edge = tuple[int, int, LinkKind, str | None, float]


def _words(text: str) -> list[str]:
    return [
        w
        for w in _WORD.findall(_fold(text))
        if len(w) > 1 and w not in STOPWORDS and not w.isdigit()  # "đệ quy": short syllables
    ]


def key_terms(text: str, k: int = KEY_TERMS) -> list[str]:
    """The asset's key terms, YAKE-style: frequent words and two-word phrases, earlier ones
    first; folded, so "Đệ quy" = "de quy" (A02 step 1)."""
    words = _words(text)
    if not words:
        return []
    found: Counter[str] = Counter(words)
    found.update(f"{a} {b}" for a, b in zip(words, words[1:], strict=False) if a != b)
    first = {}
    for n, term in enumerate(words):
        first.setdefault(term, n)
    for n, (a, b) in enumerate(zip(words, words[1:], strict=False)):
        first.setdefault(f"{a} {b}", n)
    size = len(words)

    def weight(term: str) -> float:
        bonus = 1.5 if " " in term else 1.0
        return found[term] * bonus * (1 + 1 / (1 + first[term] / max(1, size / 10)))

    phrases = [t for t in found if " " not in t or found[t] > 1]
    ranked = sorted(phrases, key=lambda t: (-weight(t), t))
    chosen: list[str] = []
    for term in ranked:
        if not any(term in other or other in term for other in chosen):
            chosen.append(term)
        if len(chosen) == k:
            break
    return chosen


def defined_terms(text: str) -> set[str]:
    """Terms the text defines: "X là …", "X is …", "**X**: …" (folded)."""
    found = {
        " ".join(_words(m[1])) for m in _DEFINES.finditer(_fold(text)) if 0 < len(_words(m[1])) <= 4
    }
    return {
        term
        for term in found
        if term not in GENERIC_TERMS and (" " in term or len(term) >= MIN_TERM_CHARS)
    }


def _bare(item: Item) -> bool:
    """An asset that says nothing but its title (a picture without text)."""
    return not Counter(_words(item[2])) - Counter(_words(item[1]))


def _is_parent(parent: Item, child: Item, picture: bool = False) -> bool:
    """`child` sat under `parent`'s heading, and they are not two parts of one section: a text
    named like its parent ("X (2)", "X — tiếp") goes on from it; a picture ("X (p. 3)") is in it."""
    title, named = _fold(parent[1]), _fold(child[1])
    if title == named or (not picture and named.startswith(title)):
        return False
    return title in [_fold(h) for h in child[3]]


def _vectors(items: list[Item]) -> dict[int, dict[str, float]]:
    """TF-IDF vector of every asset (smoothed idf, so a word in every asset still counts)."""
    counts = {item[0]: Counter(_words(f"{item[1]} {item[2]}")) for item in items}
    df: Counter[str] = Counter()
    for words in counts.values():
        df.update(set(words))
    n = len(items)
    return {
        asset_id: {w: c * (math.log((1 + n) / (1 + df[w])) + 1) for w, c in words.items()}
        for asset_id, words in counts.items()
    }


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(w, 0.0) for w, v in a.items())
    norm = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return dot / norm if norm else 0.0


def similarities(items: list[Item]) -> dict[tuple[int, int], float]:
    """Similarity of every pair (a < b): 0.6 TF-IDF cosine + 0.3 shared key terms + 0.1 same
    section of the source file (A02 step 2)."""
    vectors = _vectors(items)
    terms = {item[0]: set(key_terms(f"{item[1]} {item[2]}")) for item in items}
    found = {}
    for n, a in enumerate(items):
        for b in items[n + 1 :]:
            shared = terms[a[0]] & terms[b[0]]
            union = terms[a[0]] | terms[b[0]]
            same_section = bool(a[3]) and a[3] == b[3]
            score = (
                0.6 * _cosine(vectors[a[0]], vectors[b[0]])
                + 0.3 * (len(shared) / len(union) if union else 0)
                + 0.1 * same_section
            )
            found[(min(a[0], b[0]), max(a[0], b[0]))] = round(score, 4)
    return found


def suggest_arrows(
    items: list[Item], sims: dict[tuple[int, int], float], taken: set[frozenset[int]]
) -> list[Edge]:
    """Arrows between similar assets (≥ EDGE_MIN, at most MAX_EDGES_PER_ASSET each), with a
    rule-based label: prerequisite when a term defined in the earlier asset is used in the later
    one, "example of" when B is an example, "part of" when B sat under A's heading (two parts of
    one section are not); else related, earlier → later. An asset that is only a title (a picture)
    gets at most one arrow, "part of" from the text it sat under. Pairs the student already
    joined (`taken`) are skipped (A02 step 3)."""
    by_id = {item[0]: item for item in items}
    defined = {item[0]: defined_terms(item[2]) for item in items}
    texts = {item[0]: " ".join(_words(f"{item[1]} {item[2]}")) for item in items}
    bare = {item[0]: _bare(item) for item in items}
    count: Counter[int] = Counter()
    edges = []
    for (a, b), score in sorted(sims.items(), key=lambda kv: (-kv[1], kv[0])):
        if score < EDGE_MIN or frozenset((a, b)) in taken:
            continue
        if count[a] >= MAX_EDGES_PER_ASSET or count[b] >= MAX_EDGES_PER_ASSET:
            continue
        one, two = sorted((by_id[a], by_id[b]), key=lambda i: (i[4], i[0]))
        kind, label = LinkKind.related, None
        if bare[one[0]] or bare[two[0]]:
            parent, child = (two, one) if bare[one[0]] else (one, two)
            if bare[parent[0]] or not _is_parent(parent, child, True) or count[child[0]]:
                continue
            edges.append((parent[0], child[0], kind, "part of", score))
            count[a] += 1
            count[b] += 1
            continue
        uses = lambda x, y: any(  # noqa: E731
            re.search(rf"(?<!\w){re.escape(t)}(?!\w)", texts[y[0]]) for t in defined[x[0]]
        )
        if uses(one, two):
            kind = LinkKind.prerequisite
        elif _EXAMPLE.match(_fold(two[1])) or _EXAMPLE.match(_fold(two[2][:60])):
            label = "example of"
        elif _EXAMPLE.match(_fold(one[1])):
            one, two, label = two, one, "example of"
        elif _is_parent(one, two):
            label = "part of"
        edges.append((one[0], two[0], kind, label, score))
        count[a] += 1
        count[b] += 1
    return edges


def clusters(items: list[Item], sims: dict[tuple[int, int], float]) -> list[list[int]]:
    """Groups of strongly connected assets: connected components above CLUSTER_MIN (A02 step 4).
    Assets alone, and assets that are only a title (pictures alike by name only), stay out of
    every group."""
    parent = {item[0]: item[0] for item in items}
    bare = {item[0] for item in items if _bare(item)}

    def root(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for (a, b), score in sims.items():
        if score >= CLUSTER_MIN and a not in bare and b not in bare:
            parent[root(a)] = root(b)
    groups: dict[int, list[int]] = {}
    for item in items:
        groups.setdefault(root(item[0]), []).append(item[0])
    return sorted((sorted(g) for g in groups.values() if len(g) > 1), key=lambda g: g[0])


def _cycle_share(ids: list[int], edges: list[tuple[int, int]]) -> float:
    """Share of the arrows that lie on a cycle (Tarjan's strongly connected components)."""
    if not edges:
        return 0.0
    out: dict[int, list[int]] = {i: [] for i in ids}
    for a, b in edges:
        out.setdefault(a, []).append(b)
    index, low, stack, on, comp, counter = {}, {}, [], set(), {}, [0]

    def visit(v: int) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in out.get(v, []):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            while True:
                w = stack.pop()
                on.discard(w)
                comp[w] = v
                if w == v:
                    break

    for v in out:
        if v not in index:
            visit(v)
    on_cycle = sum(1 for a, b in edges if comp.get(a) == comp.get(b))
    return on_cycle / len(edges)


def layered(
    items: list[Item],
    edges: list[tuple[int, int]],
    size_map: dict[int, tuple[float | None, float | None]] | None = None,
) -> dict[int, BoardPosition]:
    """Prerequisites on top, later assets lower, with barycenter crossing minimization,
    custom card size preservation, and a clean grid for isolated assets (A02 step 5a)."""
    ids = [item[0] for item in items]
    if not ids:
        return {}
    sizes = size_map or {}

    def _wh(vid: int) -> tuple[float, float, float | None, float | None]:
        cw, ch = sizes.get(vid, (None, None))
        return (cw or NODE_W, ch or NODE_H, cw, ch)

    info = {item[0]: item for item in items}
    id_set = set(ids)
    valid_edges = [(a, b) for a, b in edges if a in id_set and b in id_set and a != b]
    connected_set = {v for e in valid_edges for v in e}
    connected_ids = [v for v in ids if v in connected_set]
    isolated_ids = sorted(
        [v for v in ids if v not in connected_set],
        key=lambda v: (info[v][4], v),
    )

    positions: dict[int, BoardPosition] = {}
    next_y = MARGIN_Y

    if connected_ids:
        into: dict[int, list[int]] = {i: [] for i in connected_ids}
        out_of: dict[int, list[int]] = {i: [] for i in connected_ids}
        for a, b in valid_edges:
            into[b].append(a)
            out_of[a].append(b)

        layer: dict[int, int] = {}

        def depth(v: int, path: frozenset[int]) -> int:
            if v in layer:
                return layer[v]
            found = [depth(u, path | {v}) + 1 for u in into[v] if u not in path]
            layer[v] = max(found, default=0)
            return layer[v]

        for v in connected_ids:
            depth(v, frozenset())

        rows: dict[int, list[int]] = {}
        for v in sorted(connected_ids, key=lambda v: (layer[v], info[v][4], info[v][5], v)):
            rows.setdefault(layer[v], []).append(v)

        layer_keys = sorted(rows)
        # Barycenter sweeps to minimize edge crossings between adjacent layers
        col_pos = {v: float(idx) for row in rows.values() for idx, v in enumerate(row)}
        for _ in range(4):
            for lk in layer_keys[1:]:
                rows[lk].sort(
                    key=lambda v: (
                        sum(col_pos[u] for u in into[v]) / len(into[v])
                        if into[v]
                        else col_pos[v],
                        info[v][4],
                        v,
                    )
                )
                for idx, v in enumerate(rows[lk]):
                    col_pos[v] = float(idx)
            for lk in reversed(layer_keys[:-1]):
                rows[lk].sort(
                    key=lambda v: (
                        sum(col_pos[w] for w in out_of[v]) / len(out_of[v])
                        if out_of[v]
                        else col_pos[v],
                        info[v][4],
                        v,
                    )
                )
                for idx, v in enumerate(rows[lk]):
                    col_pos[v] = float(idx)

        row_widths = [
            sum(_wh(v)[0] for v in rows[lk]) + max(0, len(rows[lk]) - 1) * NODE_GAP
            for lk in layer_keys
        ]
        total_w = max(row_widths) if row_widths else NODE_W
        cur_y = MARGIN_Y
        for r_idx, lk in enumerate(layer_keys):
            row = rows[lk]
            row_w = row_widths[r_idx]
            cur_x = MARGIN_X + max(0.0, (total_w - row_w) / 2.0)
            row_h = max(_wh(v)[1] for v in row)
            for v in row:
                vw, _, cw, ch = _wh(v)
                positions[v] = BoardPosition(
                    x=round(cur_x, 1),
                    y=round(cur_y, 1),
                    w=cw,
                    h=ch,
                )
                cur_x += vw + NODE_GAP
            cur_y += row_h + LAYER_GAP
        next_y = cur_y

    if isolated_ids:
        cols = ISOLATED_COLS
        col_widths = [NODE_W] * cols
        for idx, v in enumerate(isolated_ids):
            col_widths[idx % cols] = max(col_widths[idx % cols], _wh(v)[0])
        col_xs = [MARGIN_X]
        for c in range(1, cols):
            col_xs.append(col_xs[-1] + col_widths[c - 1] + NODE_GAP)
        cur_y = next_y
        for start in range(0, len(isolated_ids), cols):
            chunk = isolated_ids[start : start + cols]
            row_h = max(_wh(v)[1] for v in chunk)
            for c, v in enumerate(chunk):
                _, _, cw, ch = _wh(v)
                positions[v] = BoardPosition(
                    x=round(col_xs[c], 1),
                    y=round(cur_y, 1),
                    w=cw,
                    h=ch,
                )
            cur_y += row_h + LAYER_GAP * 0.75

    return positions


def force(items: list[Item], edges: list[tuple[int, int]]) -> dict[int, BoardPosition]:
    """Fruchterman–Reingold: joined assets attract, all repel. Starts on a circle in a fixed order,
    so the same input gives the same layout (A02 step 5b)."""
    ids = sorted(item[0] for item in items)
    n = len(ids)
    k = NODE_W + NODE_GAP
    radius = k * max(1.0, n / (2 * math.pi))
    pos = {
        v: [radius * math.cos(2 * math.pi * i / n), radius * math.sin(2 * math.pi * i / n)]
        for i, v in enumerate(ids)
    }
    temp = radius / 4
    for _ in range(FORCE_STEPS):
        move = {v: [0.0, 0.0] for v in ids}
        for i, a in enumerate(ids):
            for b in ids[i + 1 :]:
                dx, dy = pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]
                dist = math.hypot(dx, dy) or 0.01
                push = k * k / dist
                move[a][0] += dx / dist * push
                move[a][1] += dy / dist * push
                move[b][0] -= dx / dist * push
                move[b][1] -= dy / dist * push
        for a, b in edges:
            if a not in pos or b not in pos:
                continue
            dx, dy = pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]
            dist = math.hypot(dx, dy) or 0.01
            pull = dist * dist / k
            move[a][0] -= dx / dist * pull
            move[a][1] -= dy / dist * pull
            move[b][0] += dx / dist * pull
            move[b][1] += dy / dist * pull
        for v in ids:
            dx, dy = move[v]
            dist = math.hypot(dx, dy) or 0.01
            step = min(dist, temp)
            pos[v][0] += dx / dist * step
            pos[v][1] += dy / dist * step
        temp *= 0.95
    left = min(p[0] for p in pos.values())
    top = min(p[1] for p in pos.values())
    return {
        v: BoardPosition(x=round(p[0] - left, 1), y=round(p[1] - top, 1), w=NODE_W, h=NODE_H)
        for v, p in pos.items()
    }


def _box(p: BoardPosition) -> tuple[float, float, float, float]:
    return p.x, p.y, p.x + (p.w or NODE_W), p.y + (p.h or NODE_H)


def _centre(p: BoardPosition) -> tuple[float, float]:
    x1, y1, x2, y2 = _box(p)
    return (x1 + x2) / 2, (y1 + y2) / 2


def _crosses(a, b, c, d) -> bool:
    def turn(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return turn(a, b, c) * turn(a, b, d) < 0 and turn(c, d, a) * turn(c, d, b) < 0


def quality(positions: dict[int, BoardPosition], edges: list[tuple[int, int]]) -> dict[str, float]:
    """Layout numbers: overlapping boxes, arrow crossings, total arrow length and the confidence
    1 − (crossings + overlaps) / (arrows + assets) (A02 step 6)."""
    ids = sorted(positions)
    overlaps = 0
    for i, a in enumerate(ids):
        ax1, ay1, ax2, ay2 = _box(positions[a])
        for b in ids[i + 1 :]:
            bx1, by1, bx2, by2 = _box(positions[b])
            overlaps += ax1 < bx2 and bx1 < ax2 and ay1 < by2 and by1 < ay2
    lines = [
        (a, b, _centre(positions[a]), _centre(positions[b]))
        for a, b in edges
        if a in positions and b in positions
    ]
    crossings = 0
    for i, (a, b, p, q) in enumerate(lines):
        for c, d, r, s in lines[i + 1 :]:
            if len({a, b, c, d}) == 4 and _crosses(p, q, r, s):
                crossings += 1
    length = sum(math.dist(p, q) for _, _, p, q in lines)
    size = len(lines) + len(ids)
    confidence = 1 - min(1.0, (crossings + overlaps) / size) if size else 1.0
    return {
        "overlaps": overlaps,
        "crossings": crossings,
        "length": round(length, 1),
        "confidence": round(confidence, 3),
    }


def layout(
    items: list[Item],
    edges: list[tuple[int, int]],
    size_map: dict[int, tuple[float | None, float | None]] | None = None,
) -> tuple[dict[int, BoardPosition], str]:
    """Layered when the arrows are mostly one way, force-directed otherwise (A02 step 5)."""
    if not items:
        return {}, "layered"
    ids = [item[0] for item in items]
    if _cycle_share(ids, edges) <= CYCLE_SHARE_FOR_LAYERED:
        return layered(items, edges, size_map), "layered"
    pos = force(items, edges)
    if size_map:
        for vid, bp in pos.items():
            if vid in size_map:
                cw, ch = size_map[vid]
                bp.w = cw
                bp.h = ch
    return pos, "force"


# --- The database ------------------------------------------------------------------------------


def _items(db: Session, book_id: int) -> tuple[list[Item], dict[int, AssetRow]]:
    from src.books.assets import asset_text  # assets imports the books service

    rows = db.scalars(
        select(AssetRow)
        .where(AssetRow.book_id == book_id, AssetRow.deleted_at.is_(None))
        .order_by(AssetRow.id)
        .limit(MAX_ASSETS)
    ).all()
    items = []
    for row in rows:
        source = row.source or {}
        order = source.get("order")
        items.append(
            (
                row.id,
                row.title,
                asset_text(row)[:MAX_TEXT],
                tuple(source.get("headings") or []),
                order if order is not None else 10_000 + row.id,
                float((row.measure or {}).get("difficulty") or 0.5),
            )
        )
    return items, {row.id: row for row in rows}


def _links(db: Session, book_id: int) -> list[AssetLinkRow]:
    return list(db.scalars(select(AssetLinkRow).where(AssetLinkRow.book_id == book_id)))


def organize(
    db: Session,
    user: UserRow,
    book_id: int,
    *,
    suggest_arrows_flag: bool = True,
) -> OrganizeResult:
    """The "Organize" button: groups and positions, applied at once; optional suggested arrows
    (`by` = algorithm). The old board and arrows are kept for Undo (A02 step 7). The student's
    own arrows stay. Commits."""
    from src.books.service import get_book_for  # the service imports the planner

    book = get_book_for(db, user, book_id, "edit")
    items, _ = _items(db, book.id)
    links = _links(db, book.id)
    mine = [link for link in links if link.by != ChangedBy.algorithm.value]
    old_auto = [link for link in links if link.by == ChangedBy.algorithm.value]
    sims = similarities(items)
    taken = {frozenset((link.from_asset_id, link.to_asset_id)) for link in mine}
    edges = suggest_arrows(items, sims, taken) if suggest_arrows_flag else []
    groups = clusters(items, sims)
    pairs = [(link.from_asset_id, link.to_asset_id) for link in mine]
    pairs += [(a, b) for a, b, *_ in edges]
    board = BoardState.model_validate(book.board or {})
    size_map = {
        int(k): (v.w, v.h)
        for k, v in board.positions.items()
        if str(k).isdigit() and (v.w is not None or v.h is not None)
    }
    positions, how = layout(items, pairs, size_map)
    numbers = quality(positions, pairs)
    terms = {item[0]: key_terms(f"{item[1]} {item[2]}", 3) for item in items}
    previous = {
        "positions": {str(k): v.model_dump() for k, v in board.positions.items()},
        "clusters": [c.model_dump() for c in board.clusters],
        "links": [
            {
                "from_asset_id": link.from_asset_id,
                "to_asset_id": link.to_asset_id,
                "label": link.label,
                "kind": link.kind,
                "confidence": link.confidence,
            }
            for link in old_auto
        ],
    }
    for link in old_auto:
        db.delete(link)
    db.flush()
    added = []
    for a, b, kind, label, strength in edges:
        row = AssetLinkRow(
            book_id=book.id,
            from_asset_id=a,
            to_asset_id=b,
            label=label,
            kind=kind.value,
            by=ChangedBy.algorithm.value,
            confidence=min(1.0, strength),
        )
        db.add(row)
        added.append(row)
    db.flush()
    found = [
        BoardCluster(
            id=f"c{n}",
            label=_group_label([terms[a] for a in group]),
            asset_ids=group,
        )
        for n, group in enumerate(groups, start=1)
    ]
    new_board = BoardState(positions=positions, clusters=found, shelf=board.shelf)
    book.board = new_board.model_dump(mode="json") | {
        "undo": previous | {"added_link_ids": [row.id for row in added]}
    }
    db.commit()
    return OrganizeResult(
        board=new_board,
        added=[AssetLink.model_validate(row) for row in added],
        layout=how,
        overlaps=int(numbers["overlaps"]),
        crossings=int(numbers["crossings"]),
        confidence=numbers["confidence"],
        can_undo=True,
    )


def _group_label(term_lists: list[list[str]]) -> str:
    """The key term most assets of a group share."""
    found = Counter(t for terms in term_lists for t in terms)
    return found.most_common(1)[0][0] if found else ""


def undo(db: Session, user: UserRow, book_id: int) -> BoardState:
    """Undo the last Organize: the old positions, groups and suggested arrows come back exactly;
    arrows the student drew since stay. Commits."""
    from src.books.service import get_book_for

    book = get_book_for(db, user, book_id, "edit")
    saved = (book.board or {}).get("undo")
    if not saved:
        raise AppError("NOT_FOUND", "Nothing to undo", 404)
    for link_id in saved.get("added_link_ids", []):
        row = db.get(AssetLinkRow, link_id)
        if row is not None and row.book_id == book.id and row.by == ChangedBy.algorithm.value:
            db.delete(row)
    db.flush()
    alive = set(db.scalars(select(AssetRow.id).where(AssetRow.book_id == book.id)))
    for link in saved.get("links", []):
        if {link["from_asset_id"], link["to_asset_id"]} <= alive:
            db.add(AssetLinkRow(book_id=book.id, by=ChangedBy.algorithm.value, **link))
    existing_shelf = (book.board or {}).get("shelf")
    board = BoardState(
        positions=saved.get("positions", {}),
        clusters=saved.get("clusters", []),
        shelf=existing_shelf,
    )
    book.board = board.model_dump(mode="json")
    db.commit()
    return board


def related(db: Session, user: UserRow, asset_id: int, limit: int = 5) -> list[RelatedAsset]:
    """The assets most like this one in its Book, best first (A02 step 2)."""
    from src.books.assets import get_asset_for

    asset = get_asset_for(db, user, asset_id)
    items, rows = _items(db, asset.book_id)
    sims = similarities(items)
    found = [
        (score, b if a == asset.id else a)
        for (a, b), score in sims.items()
        if asset.id in (a, b) and score > 0
    ]
    found.sort(key=lambda pair: (-pair[0], pair[1]))
    return [
        RelatedAsset(asset_id=other, title=rows[other].title, score=round(score, 3))
        for score, other in found[:limit]
    ]


def graph(db: Session, user: UserRow, book_id: int) -> BookGraph:
    """The Book's graph view: every asset with its position, group and key terms, and every
    arrow (A02, Q4 Workplace)."""
    from src.books.service import get_book_for

    book = get_book_for(db, user, book_id)
    items, rows = _items(db, book.id)
    board = BoardState.model_validate(book.board or {})
    group_of = {a: c.id for c in board.clusters for a in c.asset_ids}
    nodes = [
        GraphNode(
            asset_id=item[0],
            title=item[1],
            format=rows[item[0]].format,
            position=board.positions.get(item[0]),
            cluster_id=group_of.get(item[0]),
            key_terms=key_terms(f"{item[1]} {item[2]}"),
            difficulty=item[5],
        )
        for item in items
    ]
    return BookGraph(
        book_id=book.id,
        nodes=nodes,
        links=[AssetLink.model_validate(link) for link in _links(db, book.id)],
        clusters=board.clusters,
    )


def place_new(db: Session, asset: AssetRow, when: datetime | None = None) -> None:
    """A new asset entered a Book: suggest its arrows to the assets like it and put it next to the
    most similar one, without moving the others (A02 "runs when a new asset enters a Book").
    Does not commit."""
    book = db.get(BookRow, asset.book_id)
    if book is None:
        return
    items, _ = _items(db, book.id)
    if len(items) < 2:
        return
    sims = {pair: s for pair, s in similarities(items).items() if asset.id in pair}
    links = _links(db, book.id)
    taken = {frozenset((link.from_asset_id, link.to_asset_id)) for link in links}
    for a, b, kind, label, strength in suggest_arrows(items, sims, taken):
        db.add(
            AssetLinkRow(
                book_id=book.id, from_asset_id=a, to_asset_id=b, label=label, kind=kind.value,
                by=ChangedBy.algorithm.value, confidence=min(1.0, strength),
                created_at=when or utcnow(),
            )
        )  # fmt: skip
    board = BoardState.model_validate(book.board or {})
    if asset.id in board.positions or not board.positions:
        return
    best = max(sims.items(), key=lambda kv: (kv[1], -min(kv[0])), default=None)
    near = None
    if best is not None and best[1] >= EDGE_MIN:
        other = best[0][0] if best[0][1] == asset.id else best[0][1]
        near = board.positions.get(other)
    if near is None:
        bottom = max(p.y + (p.h or NODE_H) for p in board.positions.values())
        spot = BoardPosition(x=0, y=bottom + LAYER_GAP, w=NODE_W, h=NODE_H)
    else:
        spot = BoardPosition(x=near.x + (near.w or NODE_W) + NODE_GAP, y=near.y, w=NODE_W, h=NODE_H)
    stored = dict(book.board or {})
    stored["positions"] = {**stored.get("positions", {}), str(asset.id): spot.model_dump()}
    book.board = stored


AI_CHECK_EVERY = timedelta(hours=6)


@jobs.register("a02_ai_check", every=AI_CHECK_EVERY)
def ai_check(db: Session, user: UserRow, now: datetime) -> None:
    """Ask AI for its arrows on one organized Book it was not asked about (A17, shadow mode):
    both versions are logged, nothing changes; the benchmark will say which is closer to the
    arrows students draw. AI sees titles and arrows only, never the content."""
    asked = set(
        db.scalars(
            select(RefereeLogRow.input_hash).where(
                RefereeLogRow.user_id == user.id, RefereeLogRow.algorithm == "A02"
            )
        )
    )
    books = db.scalars(
        select(BookRow).where(BookRow.user_id == user.id, BookRow.deleted_at.is_(None))
    ).all()
    for book in books:
        if not (book.board or {}).get("undo"):
            continue  # never organized
        titles = db.execute(
            select(AssetRow.id, AssetRow.title).where(
                AssetRow.book_id == book.id, AssetRow.deleted_at.is_(None)
            )
        ).all()
        auto = [link for link in _links(db, book.id) if link.by == ChangedBy.algorithm.value]
        table = {
            "assets": [{"id": i, "title": t} for i, t in titles],
            "arrows": [
                {"from": link.from_asset_id, "to": link.to_asset_id, "kind": link.kind}
                for link in auto
            ],
        }
        if len(titles) < 3 or input_hash(table) in asked:
            continue
        ids = {i for i, _ in titles}
        mine = OrganizeProposal(
            arrows=[
                {"from_asset_id": a["from"], "to_asset_id": a["to"], "kind": a["kind"]}
                for a in table["arrows"]
            ]
        )
        strength = [link.confidence for link in auto] or [0.0]

        def ask(client: LLMClient, table: dict = table) -> OrganizeProposal:
            return client.generate_json(load_prompt("organize_book"), str(table), OrganizeProposal)

        review(
            db,
            user,
            "A02",
            table,
            mine,
            sum(strength) / len(strength),
            ask,
            hard_checks=lambda p, ids=ids: all(
                {a.from_asset_id, a.to_asset_id} <= ids for a in p.arrows
            ),
            same=lambda a, b: (
                {(x.from_asset_id, x.to_asset_id) for x in a.arrows}
                == {(x.from_asset_id, x.to_asset_id) for x in b.arrows}
            ),
        )
        db.commit()
        return
