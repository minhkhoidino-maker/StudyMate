"""Organize a Book (A02) and search inside assets (A19), v2 WP13."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.books import organize
from src.db import engine
from src.models.schemas import LinkKind, SearchHit
from src.models.tables import ChunkRow, UserRow
from src.retrieval import assets as asset_search

API = "/api/v1"
NOTES = [
    ("Recursion", "Recursion is a function calling itself. A base case stops the recursion."),
    ("Example: factorial", "Example of recursion: factorial uses recursion with base case n=0."),
    ("Merge sort", "Merge sort splits the array in halves and uses recursion on each half."),
    ("Matrices", "A matrix has rows and columns. Matrix product needs matching sizes."),
]
ITEMS = [(n + 1, t, body, (), n, 0.5) for n, (t, body) in enumerate(NOTES)]


def _book(client: TestClient, name: str = "Algorithms") -> int:
    return client.post(f"{API}/books", json={"name": name}).json()["id"]


def _asset(client: TestClient, book_id: int, title: str, text: str) -> int:
    body = {"title": title, "content": {"format": "text", "markdown": text}}
    res = client.post(f"{API}/books/{book_id}/assets", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _filled(client: TestClient) -> tuple[int, list[int]]:
    book = _book(client)
    return book, [_asset(client, book, title, text) for title, text in NOTES]


# --- The pure part -----------------------------------------------------------------------------


def test_key_terms_fold_vietnamese() -> None:
    assert "de quy" in organize.key_terms("Đệ quy là hàm gọi chính nó. Đệ quy cần điểm dừng.")


def test_a_defined_term_makes_a_prerequisite_arrow() -> None:
    sims = organize.similarities(ITEMS)
    arrows = organize.suggest_arrows(ITEMS, sims, set())
    assert (1, 2, LinkKind.prerequisite) in [(a, b, kind) for a, b, kind, *_ in arrows]
    assert all(4 not in (a, b) for a, b, *_ in arrows)  # matrices fit nothing


def test_generic_labels_are_no_definitions() -> None:
    text = "Ví dụ: một công ty. Nguyên lý 1: đánh đổi. Ai: người học. Chi phí cơ hội là cái bỏ ra."
    assert organize.defined_terms(text) == {"chi phi co hoi"}


def test_pictures_hang_under_their_section_and_parts_of_one_section_are_siblings() -> None:
    section = ("Chương 1", "1. Kinh tế học")
    items = [
        (
            1,
            "1. Kinh tế học",
            "1. Kinh tế học\nKhan hiếm nguồn lực, lựa chọn và đánh đổi.",
            ("Chương 1",),
            0,
            0.5,
        ),
        (2, "1. Kinh tế học (p. 1)", "1. Kinh tế học (p. 1)", section, 1, 0.5),
        (3, "1. Kinh tế học (p. 1, 2)", "1. Kinh tế học (p. 1, 2)", section, 2, 0.5),
        (
            4,
            "1. Kinh tế học — tiếp",
            "Khan hiếm nguồn lực, lựa chọn và đánh đổi nữa.",
            section,
            3,
            0.5,
        ),
    ]
    arrows = organize.suggest_arrows(items, organize.similarities(items), set())
    pictures = [(a, b, label) for a, b, _, label, _ in arrows if {a, b} & {2, 3}]
    assert pictures and all(a == 1 and label == "part of" for a, _, label in pictures)
    assert all({a, b} != {2, 3} for a, b, *_ in arrows)  # never picture to picture
    assert all(label != "part of" for a, b, _, label, _ in arrows if {a, b} == {1, 4})
    assert all(
        2 not in group and 3 not in group
        for group in organize.clusters(items, organize.similarities(items))
    )


def test_pairs_the_student_joined_are_not_suggested_again() -> None:
    sims = organize.similarities(ITEMS)
    arrows = organize.suggest_arrows(ITEMS, sims, {frozenset((1, 2))})
    assert all({a, b} != {1, 2} for a, b, *_ in arrows)


def test_the_same_input_gives_the_same_layout() -> None:
    edges = [(1, 2), (2, 3), (3, 1)]  # a cycle: force-directed
    one, how = organize.layout(ITEMS, edges)
    two, _ = organize.layout(ITEMS, edges)
    assert how == "force" and one == two
    assert organize.quality(one, edges)["overlaps"] == 0


def test_a_layered_layout_puts_prerequisites_on_top() -> None:
    positions, how = organize.layout(ITEMS, [(1, 2), (2, 3)])
    assert how == "layered"
    assert positions[1].y < positions[2].y < positions[3].y


def test_mmr_prefers_a_different_passage() -> None:
    same = "recursion base case stops the recursion"
    hits = [
        SearchHit(file_id=None, file_name="a", page=0, chunk_id=1, score=0.9, snippet=same),
        SearchHit(file_id=None, file_name="b", page=0, chunk_id=2, score=0.88, snippet=same),
        SearchHit(
            file_id=None, file_name="c", page=0, chunk_id=3, score=0.8,
            snippet="merge sort splits arrays",
        ),
    ]  # fmt: skip
    assert [h.chunk_id for h in asset_search.mmr(hits, 2)] == [1, 3]


def test_passages_follow_the_format() -> None:
    quiz = {"format": "quiz", "items": [{"question": "Q1", "answer": "A1"}, {"question": "Q2"}]}
    assert asset_search.passages(quiz, "t") == ["Q1 A1\nQ2"]  # short pieces are joined
    long_text = {"format": "text", "markdown": ("word " * 300).strip()}
    assert len(asset_search.passages(long_text, "t")) == 2


# --- Through the API ---------------------------------------------------------------------------


def test_organize_adds_arrows_and_keeps_the_students_own(signed_in: TestClient) -> None:
    book, ids = _filled(signed_in)
    mine = {"from_asset_id": ids[3], "to_asset_id": ids[2], "label": "uses"}
    assert signed_in.post(f"{API}/books/{book}/links", json=mine).status_code == 201
    res = signed_in.post(f"{API}/books/{book}/organize")
    assert res.status_code == 200, res.text
    found = res.json()
    assert found["added"] and all(link["by"] == "algorithm" for link in found["added"])
    assert set(found["board"]["positions"]) == {str(i) for i in ids}
    assert found["layout"] in ("layered", "force") and 0 <= found["confidence"] <= 1
    links = signed_in.get(f"{API}/books/{book}/links").json()
    assert any(link["by"] == "user" and link["label"] == "uses" for link in links)
    contents = [signed_in.get(f"{API}/assets/{i}").json()["content"] for i in ids]
    assert [c["markdown"] for c in contents] == [text for _, text in NOTES]  # no content change
    assert "undo" not in signed_in.get(f"{API}/books/{book}").json()["board"]


def test_undo_restores_the_board_exactly(signed_in: TestClient) -> None:
    book, ids = _filled(signed_in)
    board = {"positions": {str(ids[0]): {"x": 5, "y": 7}}, "clusters": []}
    signed_in.patch(f"{API}/books/{book}", json={"board": board})
    before_links = signed_in.get(f"{API}/books/{book}/links").json()
    signed_in.post(f"{API}/books/{book}/organize")
    res = signed_in.post(f"{API}/books/{book}/organize/undo")
    assert res.status_code == 200
    restored = signed_in.get(f"{API}/books/{book}").json()["board"]
    assert restored["positions"] == {str(ids[0]): {"x": 5.0, "y": 7.0, "w": None, "h": None}}
    after = signed_in.get(f"{API}/books/{book}/links").json()
    key = lambda link: (link["from_asset_id"], link["to_asset_id"], link["kind"])  # noqa: E731
    assert sorted(map(key, after)) == sorted(map(key, before_links))
    assert signed_in.post(f"{API}/books/{book}/organize/undo").status_code == 404


def test_graph_and_related(signed_in: TestClient) -> None:
    book, ids = _filled(signed_in)
    signed_in.post(f"{API}/books/{book}/organize")
    graph = signed_in.get(f"{API}/books/{book}/graph").json()
    assert [n["asset_id"] for n in graph["nodes"]] == ids
    assert all(n["position"] for n in graph["nodes"]) and graph["nodes"][0]["key_terms"]
    related = signed_in.get(f"{API}/assets/{ids[0]}/related").json()
    assert related[0]["asset_id"] == ids[1]


def test_a_new_asset_is_placed_next_to_its_neighbour(signed_in: TestClient) -> None:
    book, ids = _filled(signed_in)
    signed_in.post(f"{API}/books/{book}/organize")
    new = _asset(signed_in, book, "Recursion tree", "A recursion tree shows each recursion call.")
    positions = signed_in.get(f"{API}/books/{book}").json()["board"]["positions"]
    assert str(new) in positions


def test_asset_search_finds_passages_and_skips_the_trash(signed_in: TestClient) -> None:
    book, ids = _filled(signed_in)
    hits = signed_in.get(f"{API}/assets/search", params={"q": "merge sort halves"}).json()
    assert hits[0]["asset_id"] == ids[2] and hits[0]["book_id"] == book
    signed_in.delete(f"{API}/assets/{ids[2]}")
    hits = signed_in.get(f"{API}/assets/search", params={"q": "merge sort halves"}).json()
    assert ids[2] not in [h["asset_id"] for h in hits]
    edited = {"content": {"format": "text", "markdown": "Quicksort picks a pivot."}}
    signed_in.patch(f"{API}/assets/{ids[3]}", json=edited)
    hits = signed_in.get(f"{API}/assets/search", params={"q": "pivot"}).json()
    assert [h["asset_id"] for h in hits] == [ids[3]]


def test_another_students_assets_are_never_found(signed_in: TestClient, client: TestClient) -> None:
    _filled(signed_in)
    other = TestClient(client.app)
    body = {"name": "Bo", "email": "bo@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    assert other.get(f"{API}/assets/search", params={"q": "recursion"}).json() == []


def test_context_adds_the_prerequisite_and_says_when_nothing_fits(signed_in: TestClient) -> None:
    book, ids = _filled(signed_in)
    link = {"from_asset_id": ids[0], "to_asset_id": ids[2], "kind": "prerequisite"}
    signed_in.post(f"{API}/books/{book}/links", json=link)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        hits, confidence = asset_search.context_for(db, user, "merge sort halves", [ids[2]])
        assert [h.asset_id for h in hits] == [ids[2], ids[0]] and confidence > 0.2
        assert asset_search.context_for(db, user, "photosynthesis", book_ids=[book]) == ([], 0)


def test_old_assets_are_indexed_by_the_backfill_job(signed_in: TestClient) -> None:
    _, ids = _filled(signed_in)
    with Session(engine) as db:
        db.query(ChunkRow).filter(ChunkRow.asset_id.is_not(None)).delete()
        db.commit()
        user = db.query(UserRow).one()
        asset_search.index_missing(db, user, None)
        assert db.query(ChunkRow).filter(ChunkRow.asset_id == ids[0]).count() == 1


def test_ai_is_asked_about_an_organized_book_once_and_changes_nothing(
    signed_in: TestClient,
) -> None:
    from src.models.tables import AssetLinkRow, RefereeLogRow

    book, _ = _filled(signed_in)
    signed_in.post(f"{API}/books/{book}/organize")
    with Session(engine) as db:
        user = db.query(UserRow).one()
        before = db.query(AssetLinkRow).count()
        organize.ai_check(db, user, None)
        organize.ai_check(db, user, None)
        assert db.query(RefereeLogRow).filter_by(algorithm="A02").count() <= 1
        assert db.query(AssetLinkRow).count() == before


def test_organize_without_suggest_arrows_keeps_only_user_arrows_and_avoids_crossings(
    signed_in: TestClient,
) -> None:
    book, ids = _filled(signed_in)
    # First run with suggest_arrows=true creates algorithm arrows
    signed_in.post(f"{API}/books/{book}/organize")
    # Add a user-drawn arrow
    mine = {"from_asset_id": ids[0], "to_asset_id": ids[1], "label": "next"}
    assert signed_in.post(f"{API}/books/{book}/links", json=mine).status_code == 201

    # Re-organize with suggest_arrows=false (UI button): no new arrows, old algorithm arrows cleared
    res = signed_in.post(f"{API}/books/{book}/organize?suggest_arrows=false")
    assert res.status_code == 200, res.text
    assert res.json()["added"] == []
    links = signed_in.get(f"{API}/books/{book}/links").json()
    assert len(links) == 1 and links[0]["by"] == "user" and links[0]["label"] == "next"

    # Barycenter crossing minimization: 6-node isolated grid wraps cleanly with >=48px margin
    isolated_items = [
        (i, f"Card {i}", f"Body {i}", (), i, 0.5) for i in range(1, 7)
    ]
    pos = organize.layered(isolated_items, [])
    assert all(p.x >= 48 and p.y >= 48 for p in pos.values())
    ys = {p.y for p in pos.values()}
    assert len(ys) == 2  # 4 cols on row 1, 2 cols on row 2

    # Crossing check: (1->4, 2->3) should reorder layer 1 so crossings == 0
    cross_items = [(i, f"N{i}", "text", (), i, 0.5) for i in range(1, 5)]
    cross_edges = [(1, 4), (2, 3)]
    cross_pos = organize.layered(cross_items, cross_edges)
    assert organize.quality(cross_pos, cross_edges)["crossings"] == 0


def test_organize_preserves_custom_card_sizes_and_link_preview_guards_private_ips(
    signed_in: TestClient,
) -> None:
    book, ids = _filled(signed_in)
    custom_board = {
        "positions": {
            str(ids[0]): {"x": 20, "y": 30, "w": 420, "h": 310},
            str(ids[1]): {"x": 500, "y": 30, "w": 360},
        },
        "clusters": [],
    }
    signed_in.patch(f"{API}/books/{book}", json={"board": custom_board})
    res = signed_in.post(f"{API}/books/{book}/organize?suggest_arrows=false")
    assert res.status_code == 200, res.text
    pos = res.json()["board"]["positions"]
    assert pos[str(ids[0])]["w"] == 420 and pos[str(ids[0])]["h"] == 310
    assert pos[str(ids[1])]["w"] == 360
    assert res.json()["overlaps"] == 0

    # SSRF guard: localhost / private URL must not be fetched and returns safe domain metadata
    priv = signed_in.get(
        f"{API}/books/link-preview", params={"url": "http://127.0.0.1:8000/secret"}
    )
    assert priv.status_code == 200
    assert priv.json()["title"] == ""
    assert priv.json()["description"] == "" and priv.json()["image"] == ""


def test_link_preview_parses_late_head_and_first_paragraph(monkeypatch) -> None:
    from src.books import link_preview

    link_preview._CACHE.clear()
    padding = "<!-- " + ("x" * 140_000) + " -->"
    html = (
        f"<html><head>{padding}"
        '<meta property="og:title" content="Algorithms Lecture Notes">'
        '<meta property="og:site_name" content="MIT OpenCourseWare">'
        "</head><body>"
        "<p>Short.</p>"
        "<p>Comprehensive introduction to algorithms and data structures for students.</p>"
        "</body></html>"
    ).encode()

    class _FakeResp:
        def __init__(self, body: bytes) -> None:
            self._body = body
            self._pos = 0
            self.headers = _FakeHeaders()

        def geturl(self) -> str:
            return "https://ocw.mit.edu/courses/6-006"

        def read(self, n: int = -1) -> bytes:
            if n < 0:
                out = self._body[self._pos :]
                self._pos = len(self._body)
                return out
            out = self._body[self._pos : self._pos + n]
            self._pos += len(out)
            return out

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

    class _FakeHeaders(dict):
        def get(self, key: str, default=None):
            return "text/html; charset=utf-8" if key.lower() == "content-type" else default

        def get_content_charset(self) -> str:
            return "utf-8"

    monkeypatch.setattr(link_preview, "_is_public_host", lambda _h: True)
    monkeypatch.setattr(
        link_preview.urllib.request, "urlopen", lambda req, timeout=5: _FakeResp(html)
    )
    res = link_preview.fetch_link_preview("https://ocw.mit.edu/courses/6-006")
    assert res["title"] == "Algorithms Lecture Notes"
    assert res["site_name"] == "MIT OpenCourseWare"
    assert "Comprehensive introduction to algorithms" in res["description"]
    link_preview._CACHE.clear()
