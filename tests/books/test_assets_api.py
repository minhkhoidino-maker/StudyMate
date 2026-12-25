"""Assets (v2 WP04, docs/v2/02 Core objects/Asset.md): every format, versions on every change,
arrows inside one Book, copy, the AI column, session notes, web links and Anki/Quizlet import;
seams S1 (asset_text) and S3 (create_asset)."""

from datetime import date, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.books import assets
from src.db import engine, utcnow
from src.models.schemas import AssetCreate
from src.models.tables import (
    AssetRow,
    AssetVersionRow,
    StudyPlanRow,
    StudySessionRow,
    UserRow,
)

API = "/api/v1"

FORMATS = [
    {"format": "text", "markdown": "A **class** is a blueprint. $E=mc^2$"},
    {"format": "quiz", "items": [{"question": "What is a class?", "answer": "A blueprint"}]},
    {
        "format": "comparison",
        "panels": [
            {"title": "TCP", "details": ["reliable"]},
            {"title": "UDP", "details": ["fast"]},
        ],
        "reference_panel": 0,
    },
    {"format": "flashcard", "cards": [{"front": "Encapsulation", "back": "Hiding state"}]},
    {"format": "image", "ocr_text": "Hình 1: sơ đồ lớp", "read_by": "ocr"},
    {"format": "video", "url": "https://example.com/v.mp4"},
    {"format": "links", "links": [{"url": "https://docs.python.org", "title": "Python docs"}]},
]


def book(client: TestClient, **body) -> int:
    res = client.post(f"{API}/books", json={"name": "OOP", **body})
    assert res.status_code == 201
    return res.json()["id"]


def asset(client: TestClient, book_id: int, content: dict, title: str = "Classes", **body) -> dict:
    res = client.post(
        f"{API}/books/{book_id}/assets", json={"title": title, "content": content, **body}
    )
    assert res.status_code == 201, res.text
    return res.json()


def other_client(client: TestClient) -> TestClient:
    other = TestClient(client.app)
    body = {"name": "Bo", "email": "bo@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    return other


@pytest.mark.parametrize("content", FORMATS, ids=[c["format"] for c in FORMATS])
def test_every_format_round_trips(signed_in: TestClient, content):
    b = book(signed_in)
    created = asset(signed_in, b, content)
    assert created["format"] == content["format"] and created["created_by"] == "user"
    assert created["version"] == 1 and created["book_id"] == b
    fetched = signed_in.get(f"{API}/assets/{created['id']}").json()
    assert fetched["content"]["format"] == content["format"]
    with Session(engine) as db:
        text = assets.asset_text(db.get(AssetRow, created["id"]))
    assert text.startswith("Classes") and len(text) > len("Classes")  # S1 reads every format


def test_invalid_content_is_rejected(signed_in: TestClient):
    b = book(signed_in)
    bad = [
        {"format": "comparison", "panels": [{"title": "only one"}]},
        {"format": "video"},
        {"format": "graph"},
    ]
    for content in bad:
        res = signed_in.post(f"{API}/books/{b}/assets", json={"title": "x", "content": content})
        assert res.status_code == 422, content


def test_protected_default_comes_from_the_book(signed_in: TestClient):
    b = book(signed_in, protected_default=True)
    assert asset(signed_in, b, FORMATS[0])["protected"] is True
    assert asset(signed_in, b, FORMATS[0], protected=False)["protected"] is False


def test_edits_save_versions_and_restore(signed_in: TestClient):
    b = book(signed_in)
    a = asset(signed_in, b, {"format": "text", "markdown": "v1"})
    url = f"{API}/assets/{a['id']}"
    v2 = signed_in.patch(url, json={"content": {"format": "text", "markdown": "v2"}}).json()
    assert v2["version"] == 2
    same = signed_in.patch(url, json={"done": True}).json()  # not a content change
    assert same["version"] == 2 and same["done"] is True
    versions = signed_in.get(f"{url}/versions").json()
    assert [v["version"] for v in versions] == [2, 1]
    assert versions[1]["content"]["markdown"] == "v1"
    back = signed_in.post(f"{url}/versions/1/restore").json()
    assert back["version"] == 3 and back["content"]["markdown"] == "v1"
    assert signed_in.post(f"{url}/versions/9/restore").status_code == 404
    res = signed_in.patch(url, json={"content": {"format": "quiz", "items": []}})
    assert res.status_code == 422  # the format cannot change


def test_trash_and_restore(signed_in: TestClient):
    b = book(signed_in)
    a = asset(signed_in, b, FORMATS[0])
    assert signed_in.delete(f"{API}/assets/{a['id']}").status_code == 204
    assert signed_in.get(f"{API}/assets/{a['id']}").status_code == 404
    assert signed_in.get(f"{API}/books/{b}/assets").json() == []
    assert len(signed_in.get(f"{API}/books/{b}/assets", params={"trash": True}).json()) == 1
    assert signed_in.post(f"{API}/assets/{a['id']}/restore").json()["deleted_at"] is None


def test_someone_elses_assets_are_404(signed_in: TestClient):
    b = book(signed_in)
    a = asset(signed_in, b, FORMATS[0])
    other = other_client(signed_in)
    assert other.get(f"{API}/assets/{a['id']}").status_code == 404
    assert other.get(f"{API}/books/{b}/assets").status_code == 404
    res = other.post(f"{API}/books/{b}/assets", json={"title": "x", "content": FORMATS[0]})
    assert res.status_code == 404
    assert other.patch(f"{API}/assets/{a['id']}", json={"title": "hack"}).status_code == 404
    mine = other.post(f"{API}/books", json={"name": "Mine"}).json()["id"]
    assert other.post(f"{API}/assets/{a['id']}/copy", json={"book_id": mine}).status_code == 404


def test_arrows_stay_inside_one_book(signed_in: TestClient):
    b, other_book = book(signed_in), book(signed_in, name="Physics")
    first, second = asset(signed_in, b, FORMATS[0]), asset(signed_in, b, FORMATS[1], "Quiz")
    outside = asset(signed_in, other_book, FORMATS[0])
    body = {"from_asset_id": first["id"], "to_asset_id": second["id"], "kind": "prerequisite"}
    link = signed_in.post(f"{API}/books/{b}/links", json={**body, "label": "needed for"})
    assert link.status_code == 201 and link.json()["by"] == "user"
    again = signed_in.post(f"{API}/books/{b}/links", json={**body, "label": "before"}).json()
    assert again["id"] == link.json()["id"] and again["label"] == "before"  # idempotent
    cross = {"from_asset_id": first["id"], "to_asset_id": outside["id"]}
    assert signed_in.post(f"{API}/books/{b}/links", json=cross).status_code == 404
    self_link = {"from_asset_id": first["id"], "to_asset_id": first["id"]}
    assert signed_in.post(f"{API}/books/{b}/links", json=self_link).status_code == 422
    signed_in.delete(f"{API}/assets/{second['id']}")
    assert signed_in.get(f"{API}/books/{b}/links").json() == []  # arrow to a trashed asset hidden
    signed_in.post(f"{API}/assets/{second['id']}/restore")
    assert signed_in.delete(f"{API}/links/{link.json()['id']}").status_code == 204
    assert signed_in.get(f"{API}/books/{b}/links").json() == []


def test_copy_to_another_book(signed_in: TestClient):
    b, target = book(signed_in), book(signed_in, name="Revision")
    a = asset(signed_in, b, FORMATS[3], "Cards")
    copy = signed_in.post(f"{API}/assets/{a['id']}/copy", json={"book_id": target})
    assert copy.status_code == 201
    body = copy.json()
    assert body["book_id"] == target and body["id"] != a["id"]
    assert body["content"] == a["content"] and body["version"] == 1


def test_accept_ai_note(signed_in: TestClient):
    b = book(signed_in)
    a = asset(signed_in, b, {"format": "text", "markdown": "Classes."})
    with Session(engine) as db:
        row = db.get(AssetRow, a["id"])
        row.ai_notes = [
            {"id": "n1", "text": "Example: class Dog.", "created_at": utcnow().isoformat()}
        ]
        db.commit()
    res = signed_in.post(f"{API}/assets/{a['id']}/ai-notes/n1/accept").json()
    assert res["content"]["markdown"] == "Classes.\n\nExample: class Dog."
    assert res["version"] == 2 and res["ai_notes"][0]["accepted"] is True
    again = signed_in.post(f"{API}/assets/{a['id']}/ai-notes/n1/accept").json()
    assert again["version"] == 2  # accepting twice changes nothing
    assert signed_in.post(f"{API}/assets/{a['id']}/ai-notes/zz/accept").status_code == 404
    versions = signed_in.get(f"{API}/assets/{a['id']}/versions").json()
    assert versions[0]["changed_by"] == "ai"


def test_session_note(signed_in: TestClient):
    b = book(signed_in)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        plan = StudyPlanRow(user_id=user.id, version=1)
        db.add(plan)
        db.flush()
        mission = StudySessionRow(
            plan_id=plan.id, task_id=None, kind="book", book_id=b,
            on_date=date(2026, 12, 12), start=time(8, 0), end=time(9, 0),
        )  # fmt: skip
        no_book = StudySessionRow(
            plan_id=plan.id, task_id=None, kind="review",
            on_date=date(2026, 12, 12), start=time(10, 0), end=time(10, 30),
        )  # fmt: skip
        db.add_all([mission, no_book])
        db.commit()
        mission_id, no_book_id = mission.id, no_book.id
    note = signed_in.post(f"{API}/sessions/{mission_id}/note", json={"text": "Did chapter 2"})
    assert note.status_code == 201
    body = note.json()
    assert body["created_by"] == "schedule" and body["source"]["session_id"] == mission_id
    assert "2026-12-12 08:00–09:00" in body["content"]["markdown"]
    assert "Did chapter 2" in body["content"]["markdown"]
    res = signed_in.post(f"{API}/sessions/{no_book_id}/note", json={"text": "x"})
    assert res.status_code == 422
    assert signed_in.post(f"{API}/sessions/999/note", json={"text": "x"}).status_code == 404


def test_web_link_and_csv_import(signed_in: TestClient):
    b = book(signed_in)
    link = signed_in.post(
        f"{API}/books/{b}/assets/link", json={"url": "https://vi.wikipedia.org/wiki/OOP"}
    ).json()
    assert link["format"] == "links" and link["created_by"] == "web_link"
    bad = signed_in.post(f"{API}/books/{b}/assets/link", json={"url": "javascript:alert(1)"})
    assert bad.status_code == 422
    anki = "Lớp\tKhuôn mẫu của đối tượng\nĐối tượng\tThể hiện của lớp\n#comment\tx\nalone\n"
    cards = signed_in.post(
        f"{API}/books/{b}/assets/import-csv", json={"title": "Anki", "text": anki}
    ).json()
    assert cards["format"] == "flashcard" and cards["created_by"] == "import"
    assert [c["front"] for c in cards["content"]["cards"]] == ["Lớp", "Đối tượng"]
    quizlet = 'term,definition\n"Polymorphism","Many forms, one interface"\n'
    parsed = assets.parse_cards(quizlet)
    assert parsed[1] == {"front": "Polymorphism", "back": "Many forms, one interface"}
    empty = signed_in.post(f"{API}/books/{b}/assets/import-csv", json={"text": "no pairs"})
    assert empty.status_code == 422


def test_version_purge_keeps_the_latest(signed_in: TestClient):
    b = book(signed_in)
    a = asset(signed_in, b, {"format": "text", "markdown": "v1"})
    signed_in.patch(
        f"{API}/assets/{a['id']}", json={"content": {"format": "text", "markdown": "v2"}}
    )
    with Session(engine) as db:
        user = db.query(UserRow).one()
        for row in db.query(AssetVersionRow).all():
            row.created_at = utcnow() - timedelta(days=40)
        db.commit()
        assets.purge_versions(db, user, utcnow())
        left = [v.version for v in db.query(AssetVersionRow).all()]
    assert left == [2]  # old versions dropped, the latest kept


def test_create_asset_seam_for_other_modules(signed_in: TestClient):
    """S3: exams, lectures and the butler create assets through create_asset."""
    b = book(signed_in)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        data = AssetCreate(
            title="Mistakes", content={"format": "quiz", "items": [{"question": "q"}]}
        )
        row = assets.create_asset(db, user, b, data, created_by="exam")
        assert row.created_by == "exam" and row.version == 1
        assert db.query(AssetVersionRow).filter_by(asset_id=row.id).count() == 1


def test_expand_thin_slide_creates_linked_ai_note_and_keeps_original(signed_in: TestClient):
    b = book(signed_in)
    slide = asset(
        signed_in,
        b,
        {"format": "text", "markdown": "- Eigenvalues: Av = lambda v\n- Characteristic polynomial"},
        title="Slide 3: Eigenvalues",
    )
    res = signed_in.post(f"{API}/assets/{slide['id']}/expand")
    assert res.status_code == 201, res.text
    expanded = res.json()
    assert expanded["id"] != slide["id"]
    assert expanded["format"] == "text"
    assert expanded["title"].startswith("[AI] ")
    assert expanded["created_by"] == "ai_chat"
    assert len(expanded["content"]["markdown"]) > 20

    # Original slide remains untouched
    orig = signed_in.get(f"{API}/assets/{slide['id']}").json()
    assert "Characteristic polynomial" in orig["content"]["markdown"]
    assert orig["version"] == 1

    # Arrow connects original -> expanded
    links = signed_in.get(f"{API}/books/{b}/links").json()
    assert any(
        lk["from_asset_id"] == slide["id"]
        and lk["to_asset_id"] == expanded["id"]
        and lk["label"] == "expands"
        for lk in links
    )

    # Empty note returns 422
    empty = asset(signed_in, b, {"format": "text", "markdown": "   "}, title="Empty")
    assert signed_in.post(f"{API}/assets/{empty['id']}/expand").status_code == 422

    # AI disabled returns 503 AI_UNAVAILABLE
    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = False
        db.commit()
    off = signed_in.post(f"{API}/assets/{slide['id']}/expand")
    assert off.status_code == 503 and off.json()["error"]["code"] == "AI_UNAVAILABLE"


def test_attach_study_file_card_and_download(signed_in: TestClient, client: TestClient):
    b = book(signed_in)
    payload = b"# Linear Algebra Notes\n\nDeterminant and inverse."
    res = signed_in.post(
        f"{API}/books/{b}/files",
        files={"file": ("lecture_notes.md", payload, "text/markdown")},
        data={"description": "Read pages 1-3"},
    )
    assert res.status_code == 201, res.text
    card = res.json()
    assert card["format"] == "file"
    assert card["title"] == "lecture_notes"
    assert card["content"]["filename"] == "lecture_notes.md"
    assert card["content"]["file_type"] == "md"
    assert card["content"]["description"] == "Read pages 1-3"
    fid = card["content"]["file_id"]
    assert fid is not None

    dl = signed_in.get(f"{API}/files/{fid}/download")
    assert dl.status_code == 200
    assert dl.content == payload

    bad = signed_in.post(
        f"{API}/books/{b}/files",
        files={"file": ("archive.zip", b"PK\x03\x04", "application/zip")},
    )
    assert bad.status_code == 415

    other = TestClient(client.app)
    other.post(
        f"{API}/auth/signup",
        json={
            "name": "Other",
            "email": "other-file@example.com",
            "password": "secret123",
            "confirm_password": "secret123",
        },
    )
    assert other.get(f"{API}/files/{fid}/download").status_code == 404
    assert (
        other.post(
            f"{API}/books/{b}/files",
            files={"file": ("hack.txt", b"hi", "text/plain")},
        ).status_code
        == 404
    )


def test_asset_for_ai_preserves_card_type_structure() -> None:
    from types import SimpleNamespace

    from src.books.assets import asset_for_ai, asset_format

    cmp_asset = SimpleNamespace(
        title="BFS vs DFS",
        content={
            "format": "comparison",
            "reference_panel": 0,
            "panels": [
                {"title": "BFS", "details": ["Queue"]},
                {"title": "DFS", "details": ["Stack"]},
            ],
        },
    )
    assert asset_format(cmp_asset) == "comparison"
    cmp_text = asset_for_ai(cmp_asset)
    assert "[Comparison]" in cmp_text
    assert "- Column: BFS [Reference]" in cmp_text
    assert "- Column: DFS" in cmp_text

    fc_asset = SimpleNamespace(
        title="Terms",
        content={"format": "flashcard", "cards": [{"front": "LIFO", "back": "Stack"}]},
    )
    assert asset_format(fc_asset) == "flashcard"
    assert "[Flashcards]" in asset_for_ai(fc_asset)
    assert "- Front: LIFO | Back: Stack" in asset_for_ai(fc_asset)

    qz_asset = SimpleNamespace(
        title="Quick Check",
        content={"format": "quiz", "items": [{"question": "2+2?", "answer": "4"}]},
    )
    assert "[Practice Q&A]" in asset_for_ai(qz_asset)
    assert "- Q: 2+2? | A: 4" in asset_for_ai(qz_asset)

    img_asset = SimpleNamespace(
        title="Diagram",
        content={
            "format": "image",
            "image_type": "diagram",
            "ocr_text": "Call stack",
            "diagram_lines": ["main -> fact"],
        },
    )
    img_text = asset_for_ai(img_asset)
    assert "[Image / OCR (diagram)]" in img_text
    assert "- main -> fact" in img_text

    vid_asset = SimpleNamespace(
        title="Video",
        content={"format": "video", "url": "https://example.com/v"},
    )
    assert "[Video]" in asset_for_ai(vid_asset)
    assert "URL: https://example.com/v" in asset_for_ai(vid_asset)

    file_asset = SimpleNamespace(
        title="Slides",
        content={"format": "file", "filename": "w4.pdf", "description": "Recursion"},
    )
    file_text = asset_for_ai(file_asset)
    assert "[Attached File]" in file_text
    assert "Filename: w4.pdf" in file_text
    assert "Description: Recursion" in file_text


def test_is_ai_content_asset_excludes_reference_only_cards() -> None:
    from types import SimpleNamespace

    from src.books.assets import is_ai_content_asset

    def _card(content: dict) -> SimpleNamespace:
        return SimpleNamespace(content=content)

    assert is_ai_content_asset(_card({"format": "text", "markdown": "Notes"})) is True
    assert is_ai_content_asset(_card({"format": "text", "markdown": "   "})) is False
    assert is_ai_content_asset(_card({"format": "video", "url": "https://x.com"})) is False
    links = [{"url": "https://x.com", "title": "X"}]
    assert is_ai_content_asset(_card({"format": "links", "links": links})) is False
    assert is_ai_content_asset(_card({"format": "image", "ocr_text": ""})) is False
    assert is_ai_content_asset(_card({"format": "image", "ocr_text": "Slide text"})) is True
    assert is_ai_content_asset(_card({"format": "file", "filename": "a.pdf"})) is False
    assert is_ai_content_asset(
        _card({"format": "file", "filename": "a.pdf", "description": "Summary"})
    ) is True


def test_ensure_image_read_triggers_only_when_unread_with_file(monkeypatch) -> None:
    from types import SimpleNamespace

    from src.books import assets as asset_mod
    from src.books import ocr

    calls: list[int] = []

    def fake_read_asset(db, user, asset_id, only_new=False):
        calls.append(asset_id)
        return SimpleNamespace(
            id=asset_id,
            content={"format": "image", "file_id": 9, "ocr_text": "Read!", "read_by": "ai"},
        )

    monkeypatch.setattr(ocr, "read_asset", fake_read_asset)
    db_stub = object()
    user_stub = object()

    # Skips already-read or missing file_id
    asset_mod.ensure_image_read(
        db_stub,
        user_stub,
        SimpleNamespace(id=1, content={"format": "image", "file_id": None}),
    )
    asset_mod.ensure_image_read(
        db_stub,
        user_stub,
        SimpleNamespace(id=2, content={"format": "image", "file_id": 5, "ocr_text": "Done"}),
    )
    assert calls == []

    # Reads unread image with file_id on demand
    updated = asset_mod.ensure_image_read(
        db_stub,
        user_stub,
        SimpleNamespace(id=3, content={"format": "image", "file_id": 9, "ocr_text": ""}),
    )
    assert calls == [3]
    assert updated.content["ocr_text"] == "Read!"
