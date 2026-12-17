"""Lecture module (A12, v2 WP14): order, units, lessons, gaps and reuse, rebuilds, the unit quiz,
the cram drill, guided solving, "explain this spot" and lessons in the plan (seam S5)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.ai.stub import StubClient
from src.books.service import schedulable_work
from src.db import engine
from src.lecture import pattern
from src.lecture.service import rebuild_changed
from src.models.schemas import LectureOutline, LectureOutlineLesson, LectureOutlineUnit
from src.models.tables import LectureLessonRow, StarEventRow, UserRow

API = "/api/v1"
NOTES = [
    ("Merge sort", "Merge sort splits the array in halves, sorts each half by recursion and then "
     "merges the halves. Merge sort runs in n log n time and needs extra memory for merging."),
    ("Recursion", "Recursion is a function calling itself on a smaller input. A base case stops "
     "the recursion. Every recursion needs a base case and a step towards it."),
    ("Factorial", "Example of recursion: factorial of n is n times factorial of n minus one, with "
     "factorial of zero equal to one as the base case of the recursion."),
]  # fmt: skip


def _item(n: int, difficulty: float = 0.5, minutes: float = 10, weak: bool = False):
    return (n, 1, f"A{n}", "", n, difficulty, minutes, "text", weak)


# --- The pure part -----------------------------------------------------------------------------


def test_prerequisites_first_then_easy_before_hard() -> None:
    items = [_item(1, 0.9), _item(2, 0.2), _item(3, 0.5)]
    sequence, broken = pattern.order(items, [(3, 1, 0.8)])
    assert sequence == [2, 3, 1] and broken == []


def test_weak_topics_come_earlier_at_the_same_difficulty() -> None:
    sequence, _ = pattern.order([_item(1), _item(2, weak=True)], [])
    assert sequence == [2, 1]


def test_a_cycle_is_broken_at_its_weakest_arrow() -> None:
    sequence, broken = pattern.order([_item(1), _item(2)], [(1, 2, 0.9), (2, 1, 0.3)])
    assert sequence == [1, 2] and broken == [(2, 1, 0.3)]


def test_units_follow_groups_and_lessons_stay_between_20_and_60_minutes() -> None:
    minutes = {1: 15, 2: 15, 3: 40, 4: 10, 5: 70}
    assert pattern.units([1, 2, 3, 4, 5], [[1, 2], [3, 4]], minutes) == [[1, 2], [3, 4, 5]]
    assert pattern.lessons([1, 2, 3, 4, 5], minutes) == [[1, 2], [3, 4], [5]]


def test_a_concept_used_twice_and_never_explained_is_a_gap() -> None:
    body = "the pointer moves; the pointer points to memory"
    items = [(1, 1, "Lists", body, 0, 0.5, 10, "text", False),
             (2, 1, "Arrays", body, 1, 0.5, 10, "text", False)]  # fmt: skip
    assert "pointer" in pattern.concept_gaps(items)
    explained = [*items, (3, 1, "Pointer", "A pointer is an address.", 2, 0.5, 5, "text", False)]
    assert "pointer" not in pattern.concept_gaps(explained)


# --- Through the API ---------------------------------------------------------------------------


def _course(client: TestClient, code: str = "DSA") -> int:
    return client.post(f"{API}/courses", json={"code": code, "name": code}).json()["id"]


def _book(client: TestClient, course: int, name: str = "Algorithms", **body) -> int:
    res = client.post(f"{API}/books", json={"name": name, "course_id": course, **body})
    return res.json()["id"]


def _asset(client: TestClient, book: int, title: str, text: str) -> int:
    body = {"title": title, "content": {"format": "text", "markdown": text}}
    res = client.post(f"{API}/books/{book}/assets", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _lecture(client: TestClient, **book_body) -> tuple[int, list[int], dict]:
    course = _course(client)
    book = _book(client, course, **book_body)
    ids = [_asset(client, book, title, text) for title, text in NOTES]
    res = client.post(f"{API}/lectures", json={"book_ids": [book]})
    assert res.status_code == 201, res.text
    return book, ids, res.json()


def _order(view: dict) -> list[int]:
    return [a for unit in view["units"] for lesson in unit["lessons"] for a in lesson["asset_ids"]]


def test_a_lecture_teaches_the_basics_first(signed_in: TestClient) -> None:
    _, ids, view = _lecture(signed_in)
    order = _order(view)
    assert sorted(order) == sorted(ids)
    assert order.index(ids[1]) < order.index(ids[2])  # recursion before its example
    assert view["lecture"]["title"] == "Algorithms" and view["units"]
    assert 0 <= view["lecture"]["confidence"] <= 1


def test_books_of_two_courses_are_refused(signed_in: TestClient) -> None:
    one = _book(signed_in, _course(signed_in, "A1"), "One")
    two = _book(signed_in, _course(signed_in, "B2"), "Two")
    assert signed_in.post(f"{API}/lectures", json={"book_ids": [one, two]}).status_code == 422


def test_an_explanation_from_another_book_of_the_course_is_reused(signed_in: TestClient) -> None:
    course = _course(signed_in)
    book = _book(signed_in, course)
    body = "the pointer moves to the next node; the pointer points to memory"
    _asset(signed_in, book, "Linked lists", body)
    _asset(signed_in, book, "Trees", body)
    other = _book(signed_in, course, "Basics")
    explained = _asset(signed_in, other, "Pointer", "A pointer is the address of a value.")
    view = signed_in.post(f"{API}/lectures", json={"book_ids": [book]}).json()
    order = _order(view)
    assert order[0] == explained and "pointer" not in view["gaps"]


def test_lessons_done_finish_the_unit_and_earn_stars(signed_in: TestClient) -> None:
    _, _, view = _lecture(signed_in)
    lessons = [lesson for unit in view["units"] for lesson in unit["lessons"]]
    for lesson in lessons:
        res = signed_in.patch(f"{API}/lessons/{lesson['id']}", json={"status": "done"})
        assert res.status_code == 200 and res.json()["status"] == "done"
    again = signed_in.get(f"{API}/lectures/{view['lecture']['id']}").json()
    assert all(unit["done"] for unit in again["units"])
    with Session(engine) as db:
        actions = {row.action for row in db.query(StarEventRow)}
    assert {"lesson_done", "unit_done"} <= actions


def test_a_changed_book_flags_outdated_then_single_rebuild_updates(signed_in: TestClient) -> None:
    book, ids, view = _lecture(signed_in)
    lecture = view["lecture"]["id"]
    assert not view["lecture"]["outdated"]
    lesson = next(x for unit in view["units"] for x in unit["lessons"] if ids[1] in x["asset_ids"])
    signed_in.patch(f"{API}/lessons/{lesson['id']}", json={"status": "done"})
    edited = {"content": {"format": "text", "markdown": NOTES[1][1] + " Tail recursion too."}}
    assert signed_in.patch(f"{API}/assets/{ids[1]}", json=edited).status_code == 200
    _asset(signed_in, book, "Binary search", "Binary search halves the range each step.")
    with Session(engine) as db:
        rebuild_changed(db, db.query(UserRow).one(), None)
    flagged = signed_in.get(f"{API}/lectures/{lecture}").json()
    assert flagged["lecture"]["outdated"] is True
    changes = flagged["lecture"]["changes"]
    assert any(c.startswith("new: ") for c in changes)
    assert any(c.startswith("changed: ") for c in changes)
    flagged_lesson = next(
        x for unit in flagged["units"] for x in unit["lessons"] if ids[1] in x["asset_ids"]
    )
    assert flagged_lesson["changed"] is True

    # Clicking the single Update button rebuilds with AI, clears outdated, and resets stale lessons.
    rebuilt = signed_in.post(f"{API}/lectures/{lecture}/rebuild")
    assert rebuilt.status_code == 200, rebuilt.text
    after = rebuilt.json()
    assert after["lecture"]["outdated"] is False
    assert after["lecture"]["changes"] == []
    redone = next(x for unit in after["units"] for x in unit["lessons"] if ids[1] in x["asset_ids"])
    assert redone["status"] == "todo" and redone["changed"] is True


def test_ai_outline_filters_hallucinated_ids_and_keeps_missed_assets(signed_in: TestClient) -> None:
    course = _course(signed_in)
    book = _book(signed_in, course, "DSA Notes")
    ids = [_asset(signed_in, book, title, text) for title, text in NOTES]

    StubClient.register(
        LectureOutline,
        lambda _s, _u: LectureOutline(
            title="Mastering Recursion & Divide-and-Conquer",
            units=[
                LectureOutlineUnit(
                    title="Unit 1: Recursion Foundations",
                    summary="Learn base cases and recursive decomposition.",
                    lessons=[
                        LectureOutlineLesson(
                            title="Understanding Recursion",
                            objective="Explain base cases and recursive steps.",
                            # 999999 is hallucinated; ids[0] is missed
                            asset_ids=[ids[1], 999999, ids[2]],
                            estimated_minutes=25,
                            missing_concepts=["Call stack"],
                        )
                    ],
                )
            ],
        ),
    )
    res = signed_in.post(f"{API}/lectures", json={"book_ids": [book]})
    assert res.status_code == 201, res.text
    view = res.json()
    assert view["lecture"]["title"] == "Mastering Recursion & Divide-and-Conquer"
    assert view["units"][0]["unit"]["summary"] == "Learn base cases and recursive decomposition."
    assert view["gaps"] == ["Call stack"]
    order = _order(view)
    assert 999999 not in order
    assert set(order) == set(ids)  # missed asset ids[0] was rescued


def test_lazy_lesson_generation_and_highlight_to_explain(signed_in: TestClient) -> None:
    _, _, view = _lecture(signed_in)
    lesson = view["units"][0]["lessons"][0]
    assert lesson["content_markdown"] is None

    gen = signed_in.post(f"{API}/lessons/{lesson['id']}/generate")
    assert gen.status_code == 200, gen.text
    generated = gen.json()
    assert generated["content_markdown"] and generated["generated_at"]

    # Put rich Markdown (table with pipes inside backticks, H4, blockquote, citation) to verify
    # Markdown-tolerant highlight matching across rendered elements.
    with Session(engine) as db:
        row = db.get(LectureLessonRow, lesson["id"])
        row.content_markdown = (
            "#### Quy trình tổng quan\n\n"
            "| Thành phần | Mô tả |\n"
            "|---|---|\n"
            "| **Broadcaster thread** (`_udp_broadcast_thread`)"
            " | Gửi gói `HELLO|<name>|<tcp_port>` |\n\n"
            "> *Xem thêm trong [Asset #248].*\n\n"
            "A **base case** stops the recursion cleanly."
        )
        db.commit()

    # Highlight rendered plain text across bold markers
    explained = signed_in.post(
        f"{API}/lessons/{lesson['id']}/explain",
        json={"selection": "base case stops the recursion", "question": "Why is it required?"},
    )
    assert explained.status_code == 200, explained.text
    notes = explained.json()["ai_notes"]
    assert len(notes) == 1
    assert notes[0]["highlight"] == "base case stops the recursion"
    assert notes[0]["question"] == "Why is it required?"

    # Highlight across rendered table cells (pipe inside backticks) and blockquote citation
    sel_text = "Broadcaster thread (_udp_broadcast_thread) Gửi gói HELLO|<name>|<tcp_port>"
    table_sel = signed_in.post(
        f"{API}/lessons/{lesson['id']}/explain",
        json={"selection": sel_text},
    )
    assert table_sel.status_code == 200, table_sel.text
    quote_sel = signed_in.post(
        f"{API}/lessons/{lesson['id']}/explain",
        json={"selection": "Xem thêm trong Asset #248."},
    )
    assert quote_sel.status_code == 200, quote_sel.text

    # Selection not in lesson returns 422
    bad = signed_in.post(
        f"{API}/lessons/{lesson['id']}/explain",
        json={"selection": "text that does not exist anywhere"},
    )
    assert bad.status_code == 422

    # Deleting all notes persists
    for note in quote_sel.json()["ai_notes"]:
        deleted = signed_in.delete(f"{API}/lessons/{lesson['id']}/notes/{note['id']}")
        assert deleted.status_code == 200
    assert deleted.json()["ai_notes"] == []


def test_no_ai_mode_requires_ai_for_lecture_actions(signed_in: TestClient) -> None:
    book, _, view = _lecture(signed_in)
    lecture_id = view["lecture"]["id"]
    lesson_id = view["units"][0]["lessons"][0]["id"]
    gen = signed_in.post(f"{API}/lessons/{lesson_id}/generate")
    assert gen.status_code == 200
    snippet = gen.json()["content_markdown"].splitlines()[0][:40]

    # Turn off AI for this account (No-AI mode)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = False
        db.commit()

    for res in (
        signed_in.post(f"{API}/lectures", json={"book_ids": [book]}),
        signed_in.post(f"{API}/lectures/{lecture_id}/rebuild"),
        signed_in.post(f"{API}/lessons/{lesson_id}/generate", json={"force": True}),
        signed_in.post(
            f"{API}/lessons/{lesson_id}/explain",
            json={"selection": snippet},
        ),
    ):
        assert res.status_code == 503, res.text
        assert res.json()["error"]["code"] == "AI_UNAVAILABLE"


def test_unit_quiz_cram_drill_and_guided_solving(signed_in: TestClient) -> None:
    _, _, view = _lecture(signed_in)
    unit = view["units"][0]["unit"]["id"]
    quiz = signed_in.post(f"{API}/units/{unit}/quiz")
    if quiz.status_code == 422:  # too little text for five questions in this unit
        assert quiz.json()["error"]["code"] == "NOT_ENOUGH_CONTENT"
        quiz = signed_in.post(f"{API}/lectures/{view['lecture']['id']}/cram")
    assert quiz.status_code == 201, quiz.text
    exam = quiz.json()["id"]
    question = signed_in.get(f"{API}/exams/{exam}/questions").json()[0]["id"]
    hint = signed_in.post(f"{API}/lectures/guided-hint", json={"question_id": question, "step": 1})
    assert hint.status_code == 200 and not hint.json()["final"]
    full = signed_in.post(f"{API}/lectures/guided-hint", json={"question_id": question, "step": 3})
    assert full.json()["final"] and full.json()["text"]
    cram = signed_in.post(f"{API}/lectures/{view['lecture']['id']}/cram")
    assert cram.status_code == 201 and cram.json()["title"].startswith("Cram: ")


def test_explain_puts_a_highlighted_note_in_the_ai_column(signed_in: TestClient) -> None:
    _, ids, _ = _lecture(signed_in)
    body = {"asset_id": ids[1], "selection": "A base case stops the recursion"}
    res = signed_in.post(f"{API}/lectures/explain", json=body)
    if res.status_code == 503:  # the AI is off for this account
        assert res.json()["error"]["code"] == "AI_UNAVAILABLE"
        return
    assert res.status_code == 200, res.text
    note = res.json()["ai_notes"][-1]
    assert note["highlight"] == body["selection"] and not note["accepted"]
    assert res.json()["content"]["markdown"] == NOTES[1][1]  # the content never changes
    bad = {"asset_id": ids[1], "selection": "something not in the note"}
    assert signed_in.post(f"{API}/lectures/explain", json=bad).status_code == 422


def test_a_scheduled_lecture_plans_its_book_in_lecture_order(signed_in: TestClient) -> None:
    book, ids, view = _lecture(signed_in, schedule=True)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        items = [i for i in schedulable_work(db, user) if i.book_id == book]
    assert len(items) == 1 and items[0].kind == "lesson"
    assert [p.asset_id for p in items[0].parts] == _order(view)
    first = view["units"][0]["lessons"][0]
    signed_in.patch(f"{API}/lessons/{first['id']}", json={"status": "done"})
    signed_in.patch(f"{API}/lectures/{view['lecture']['id']}", json={"schedule": False})
    with Session(engine) as db:
        user = db.query(UserRow).one()
        items = [i for i in schedulable_work(db, user) if i.book_id == book]
    assert items[0].kind == "book"  # the switch is off: the Book is planned as it is


def test_another_students_lecture_is_not_found(signed_in: TestClient, client: TestClient) -> None:
    _, _, view = _lecture(signed_in)
    other = TestClient(client.app)
    body = {"name": "Bo", "email": "bo@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    other.post(f"{API}/auth/signup", json=body)
    assert other.get(f"{API}/lectures/{view['lecture']['id']}").status_code == 404
    assert other.get(f"{API}/lectures").json() == []


def test_lesson_supplement_rewrite_clears_notes_and_reset_returns_to_book(
    signed_in: TestClient,
) -> None:
    _, _, view = _lecture(signed_in)
    lesson = view["units"][0]["lessons"][0]
    lid = lesson["id"]
    assert lesson["content_markdown"] is None and lesson["ai_supplement_markdown"] is None

    # 1. Add AI supplement without overwriting content_markdown (Book content stays primary)
    sup = signed_in.post(f"{API}/lessons/{lid}/generate", json={"mode": "supplement"})
    assert sup.status_code == 200, sup.text
    sup_data = sup.json()
    assert sup_data["content_markdown"] is None
    assert sup_data["ai_supplement_markdown"]

    # Highlight-to-explain works on the AI supplement text even when content_markdown is None
    sup_line = sup_data["ai_supplement_markdown"].splitlines()[0].lstrip("# ").strip()[:40]
    if sup_line:
        ex = signed_in.post(f"{API}/lessons/{lid}/explain", json={"selection": sup_line})
        assert ex.status_code == 200, ex.text
        assert len(ex.json()["ai_notes"]) == 1

    # 2. Force-rewrite whole lesson replaces content_markdown AND clears existing highlight notes
    rewritten = signed_in.post(
        f"{API}/lessons/{lid}/generate", json={"force": True, "mode": "rewrite"}
    )
    assert rewritten.status_code == 200, rewritten.text
    rw_data = rewritten.json()
    assert rw_data["content_markdown"] and rw_data["ai_notes"] == []
    assert rw_data["ai_supplement_markdown"] == sup_data["ai_supplement_markdown"]

    # 3. Reset supplement keeps rewrite; reset rewrite clears content_markdown + notes back to Book
    ex2 = signed_in.post(
        f"{API}/lessons/{lid}/explain",
        json={"selection": rw_data["content_markdown"].splitlines()[0].lstrip("# ").strip()[:40]},
    )
    assert ex2.status_code == 200 and len(ex2.json()["ai_notes"]) == 1

    del_sup = signed_in.delete(f"{API}/lessons/{lid}/generated", params={"part": "supplement"})
    assert del_sup.status_code == 200
    assert del_sup.json()["ai_supplement_markdown"] is None
    assert del_sup.json()["content_markdown"] == rw_data["content_markdown"]

    del_rw = signed_in.delete(f"{API}/lessons/{lid}/generated", params={"part": "rewrite"})
    assert del_rw.status_code == 200
    assert del_rw.json()["content_markdown"] is None
    assert del_rw.json()["ai_notes"] == []


def test_manual_lecture_creation_no_ai_text_cards_only(signed_in: TestClient) -> None:
    from src.books.ai_build import ON_DEMAND_MARKER

    course = _course(signed_in, "MNL")
    book = _book(signed_in, course, name="Manual Book")
    t1 = _asset(signed_in, book, "Intro Note", "First written note.")
    t2 = _asset(signed_in, book, "AI Skeleton Card", ON_DEMAND_MARKER)
    # Small practice/resource cards (links, quiz, flashcard, file) are grouped into 1 lesson
    l1 = signed_in.post(
        f"{API}/books/{book}/assets",
        json={
            "title": "Links Card",
            "content": {"format": "links", "links": [{"title": "Ref", "url": "https://x.com"}]},
        },
    ).json()["id"]
    q1 = signed_in.post(
        f"{API}/books/{book}/assets",
        json={
            "title": "Quiz Card",
            "content": {"format": "quiz", "items": [{"question": "Q1", "answer": "A1"}]},
        },
    ).json()["id"]
    # Empty cards are skipped when building a lecture
    signed_in.post(
        f"{API}/books/{book}/assets",
        json={"title": "Empty Flashcard", "content": {"format": "flashcard", "cards": []}},
    )
    empty_book = _book(signed_in, course, name="Zero Text Book")

    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = False
        db.commit()

    res = signed_in.post(f"{API}/lectures", json={"book_ids": [book], "use_ai": False})
    assert res.status_code == 201, res.text
    view = res.json()
    assert view["lecture"]["ai_structured"] is False
    assert len(view["units"]) == 1
    lessons = view["units"][0]["lessons"]
    assert [ls["title"] for ls in lessons] == [
        "Intro Note",
        "AI Skeleton Card",
        "Practice & Resources",
    ]
    assert lessons[2]["asset_ids"] == [l1, q1]
    assert _order(view) == [t1, t2, l1, q1]

    # Empty book (0 text cards) is still allowed when creating manually
    empty_res = signed_in.post(
        f"{API}/lectures", json={"book_ids": [empty_book], "use_ai": False}
    )
    assert empty_res.status_code == 201, empty_res.text
    empty_view = empty_res.json()
    assert len(empty_view["units"]) == 1
    assert empty_view["units"][0]["lessons"] == []
    quiz_empty = signed_in.post(f"{API}/units/{empty_view['units'][0]['unit']['id']}/quiz")
    assert quiz_empty.status_code == 422
    assert quiz_empty.json()["error"]["code"] == "NOT_ENOUGH_CONTENT"


def test_manual_units_move_lessons_and_sync_no_ai(signed_in: TestClient) -> None:
    course = _course(signed_in, "GRP")
    book = _book(signed_in, course, name="Grouped Book")
    a1 = _asset(signed_in, book, "Topic A", "Body A")
    a2 = _asset(signed_in, book, "Topic B", "Body B")

    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = False
        db.commit()

    created = signed_in.post(f"{API}/lectures", json={"book_ids": [book], "use_ai": False})
    assert created.status_code == 201, created.text
    view = created.json()
    lec_id = view["lecture"]["id"]
    l1_id = view["units"][0]["lessons"][0]["id"]
    l2_id = view["units"][0]["lessons"][1]["id"]

    # Create second manual group and rename it
    add_u = signed_in.post(f"{API}/lectures/{lec_id}/units", json={"title": "Group Two"})
    assert add_u.status_code == 201, add_u.text
    u2_id = add_u.json()["units"][1]["unit"]["id"]

    ren = signed_in.patch(f"{API}/units/{u2_id}", json={"title": "Practice Group"})
    assert ren.status_code == 200
    assert ren.json()["units"][1]["unit"]["title"] == "Practice Group"

    # Move Topic A into Group Two and add Topic C to the Book, then manual rebuild without AI
    mv = signed_in.patch(f"{API}/lessons/{l1_id}", json={"unit_id": u2_id})
    assert mv.status_code == 200, mv.text

    a3 = _asset(signed_in, book, "Topic C", "Body C")
    rebuilt = signed_in.post(f"{API}/lectures/{lec_id}/rebuild")
    assert rebuilt.status_code == 200, rebuilt.text
    rb_view = rebuilt.json()
    assert len(rb_view["units"]) == 2
    assert rb_view["units"][0]["lessons"][0]["id"] == l2_id
    assert [ls["title"] for ls in rb_view["units"][0]["lessons"]] == ["Topic B", "Topic C"]
    assert [ls["title"] for ls in rb_view["units"][1]["lessons"]] == ["Topic A"]
    assert sorted(_order(rb_view)) == sorted([a1, a2, a3])

    # Reorder Topic C before Topic B within the first group without AI
    c_id = rb_view["units"][0]["lessons"][1]["id"]
    reordered = signed_in.patch(f"{API}/lessons/{c_id}", json={"position": 0})
    assert reordered.status_code == 200, reordered.text
    after_order = signed_in.get(f"{API}/lectures/{lec_id}").json()
    assert [ls["title"] for ls in after_order["units"][0]["lessons"]] == ["Topic C", "Topic B"]

    # Delete Group Two -> Topic A moves back into first remaining group
    deleted = signed_in.delete(f"{API}/units/{u2_id}")
    assert deleted.status_code == 200, deleted.text
    del_view = deleted.json()
    assert len(del_view["units"]) == 1
    assert len(del_view["units"][0]["lessons"]) == 3


def test_reorder_and_move_lesson_assets(signed_in: TestClient) -> None:
    course = _course(signed_in, "MVA")
    book = _book(signed_in, course, name="Cards Book")
    a1 = _asset(signed_in, book, "Note A", "Body A")
    f1 = signed_in.post(
        f"{API}/books/{book}/assets",
        json={
            "title": "Flashcards",
            "content": {"format": "flashcard", "cards": [{"front": "Q", "back": "A"}]},
        },
    ).json()["id"]
    l1 = signed_in.post(
        f"{API}/books/{book}/assets",
        json={
            "title": "Links",
            "content": {"format": "links", "links": [{"title": "Ref", "url": "https://x.com"}]},
        },
    ).json()["id"]

    lec = signed_in.post(f"{API}/lectures", json={"book_ids": [book], "use_ai": False}).json()
    lessons = lec["units"][0]["lessons"]
    assert len(lessons) == 2
    note_lesson_id = lessons[0]["id"]
    grouped_lesson_id = lessons[1]["id"]
    assert lessons[1]["asset_ids"] == [f1, l1]

    # Reorder cards inside the grouped lesson
    reord = signed_in.patch(
        f"{API}/lessons/{grouped_lesson_id}", json={"asset_ids": [l1, f1]}
    )
    assert reord.status_code == 200, reord.text
    assert reord.json()["asset_ids"] == [l1, f1]

    # Move Links card into Note A lesson
    mv1 = signed_in.post(
        f"{API}/lessons/{grouped_lesson_id}/move-asset",
        json={"asset_id": l1, "target_lesson_id": note_lesson_id},
    )
    assert mv1.status_code == 200, mv1.text
    u1_lessons = mv1.json()["units"][0]["lessons"]
    assert len(u1_lessons) == 2
    assert u1_lessons[0]["asset_ids"] == [a1, l1]
    assert u1_lessons[1]["asset_ids"] == [f1]

    # Move last card (Flashcards) out of grouped lesson -> empty grouped lesson is cleaned up
    mv2 = signed_in.post(
        f"{API}/lessons/{grouped_lesson_id}/move-asset",
        json={"asset_id": f1, "target_lesson_id": note_lesson_id, "position": 1},
    )
    assert mv2.status_code == 200, mv2.text
    u1_after = mv2.json()["units"][0]["lessons"]
    assert len(u1_after) == 1
    assert u1_after[0]["asset_ids"] == [a1, f1, l1]



