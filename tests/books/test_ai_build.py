"""2-step AI document-to-whiteboard chapter builder tests (v2.23)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.ai.llm import LLMError
from src.books import ai_build
from src.core.config import get_settings
from src.db import engine
from src.models.tables import UserRow
from tests.books import sample_files as samples

API = "/api/v1"
DOC_MD = (
    "# Chương 1: Ma trận\n\n"
    "Định nghĩa ma trận m x n.\n\n"
    "Phép cộng và nhân ma trận.\n\n"
    "# Chương 2: Định thức\n\n"
    "Định thức của ma trận vuông.\n\n"
    "Ma trận khả nghịch khi det(A) != 0.\n"
)


@pytest.fixture(autouse=True)
def own_upload_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", tmp_path / "uploads")


def _upload(client: TestClient, name: str, data: bytes | str, **form):
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return client.post(f"{API}/books/upload", files={"file": (name, raw)}, data=form)


def test_ai_build_false_saves_file_and_leaves_empty_whiteboard(signed_in: TestClient) -> None:
    res = _upload(signed_in, "linear_algebra.md", DOC_MD, mode="new_book", ai_build="false")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["book"]["name"] == "linear_algebra"
    assert body["file"]["id"] > 0
    assert body["assets"] == []


def test_ai_build_true_with_ai_off_leaves_empty_whiteboard(signed_in: TestClient) -> None:
    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = False
        db.commit()

    pptx_bytes = samples.pptx([("Intro", ["Bullet 1", "Bullet 2"])])
    res = _upload(signed_in, "slides.pptx", pptx_bytes, mode="new_book", ai_build="true")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["file"]["id"] > 0
    assert body["assets"] == []


def test_ai_build_true_when_step1_fails_keeps_file_and_empty_whiteboard(
    signed_in: TestClient, monkeypatch
) -> None:
    class _BrokenLLM:
        name = "broken"
        timeout_s = 90.0

        def generate_json(self, *args, **kwargs):
            raise LLMError("LLM_UNAVAILABLE", "429 busy")

    monkeypatch.setattr(ai_build, "_llm", lambda db, user: _BrokenLLM())
    res = _upload(signed_in, "notes.md", DOC_MD, mode="new_book", ai_build="true")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["file"]["id"] > 0
    assert body["assets"] == []


def test_ai_build_two_step_creates_chapters_arrows_and_fills_content(signed_in: TestClient) -> None:
    res = _upload(signed_in, "algebra.md", DOC_MD, mode="new_book", ai_build="true")
    assert res.status_code == 201, res.text
    body = res.json()
    book_id = body["book"]["id"]
    assert len(body["assets"]) >= 1

    # Background Step 2 fills all chapters sequentially one by one (Chapter 1 -> Chapter 2 -> ...)
    assets = signed_in.get(f"{API}/books/{book_id}/assets").json()
    assert len(assets) == len(body["assets"])
    for a in assets:
        assert a["format"] == "text"
        assert a["created_by"] == "ai_chat"
        md = a["content"]["markdown"]
        assert ai_build.PENDING_MARKER not in md
        assert ai_build.QUEUED_MARKER not in md
        assert ai_build.ON_DEMAND_MARKER not in md
        assert len(md) > 10

    if len(assets) >= 2:
        links = signed_in.get(f"{API}/books/{book_id}/links").json()
        assert any(
            lk["from_asset_id"] == assets[0]["id"]
            and lk["to_asset_id"] == assets[1]["id"]
            and lk["kind"] == "prerequisite"
            for lk in links
        )


def test_ai_build_background_runs_sequentially_and_skips_manually_edited(
    signed_in: TestClient, monkeypatch
) -> None:
    """Chapter 1 finishes before Chapter 2 starts; manual edits are never overwritten."""
    from src.models.schemas import BookChapterPlan, BookOutlinePlan
    from src.models.tables import AssetRow

    call_log: list[tuple[str, bool]] = []

    class _TrackingLLM:
        name = "stub"
        timeout_s = 90.0

        def generate_json(self, *args, **kwargs):
            return BookOutlinePlan(
                chapters=[
                    BookChapterPlan(
                        title="Chương 1: Ma trận",
                        start_block=0,
                        end_block=2,
                        is_thin_slide=False,
                        summary="Tóm tắt chương 1",
                    ),
                    BookChapterPlan(
                        title="Chương 2: Định thức",
                        start_block=3,
                        end_block=5,
                        is_thin_slide=False,
                        summary="Tóm tắt chương 2",
                    ),
                ]
            )

        def generate_text(self, system: str, prompt_body: str) -> str:
            # Verify Chapter 1 is already committed before Chapter 2's LLM call begins
            with Session(engine) as check_db:
                rows = (
                    check_db.query(AssetRow)
                    .filter(AssetRow.deleted_at.is_(None))
                    .order_by(AssetRow.id.asc())
                    .all()
                )
                ch1_done = bool(rows) and ai_build.PENDING_MARKER not in str(
                    (rows[0].content or {}).get("markdown") or ""
                )
                if "Chapter title: Chương 2: Định thức" in prompt_body:
                    assert ch1_done, "Chapter 1 must finish before Chapter 2 starts"
                    assert ai_build.PENDING_MARKER in str(
                        (rows[1].content or {}).get("markdown") or ""
                    )
            title = "ch1" if "Chapter title: Chương 1: Ma trận" in prompt_body else "ch2"
            call_log.append((title, True))
            return f"## Nội dung AI cho {title}\n\nChi tiết bài học."

    monkeypatch.setattr(ai_build, "_llm", lambda db, user: _TrackingLLM())
    res = _upload(signed_in, "algebra.md", DOC_MD, mode="new_book", ai_build="true")
    assert res.status_code == 201, res.text
    assert [name for name, _ in call_log] == ["ch1", "ch2"]

    book_id = res.json()["book"]["id"]
    assets = signed_in.get(f"{API}/books/{book_id}/assets").json()
    assert len(assets) == 2
    assert "Nội dung AI cho ch1" in assets[0]["content"]["markdown"]
    assert "Nội dung AI cho ch2" in assets[1]["content"]["markdown"]

    # If a chapter already has student/manual content (no placeholder), background skips it
    call_log.clear()
    ai_build.fill_chapters_background(
        user_id=1,
        book_id=book_id,
        jobs_data=[(assets[1]["id"], "raw text", False)],
    )
    assert call_log == []


def test_rebuild_empty_book_and_rewrite_single_card(signed_in: TestClient) -> None:
    # 1. Upload with ai_build=false -> empty whiteboard
    up = _upload(signed_in, "algebra.md", DOC_MD, mode="new_book", ai_build="false").json()
    book_id = up["book"]["id"]
    assert up["assets"] == []

    # 2. Inside the Book, trigger POST /books/{id}/ai-build
    built = signed_in.post(f"{API}/books/{book_id}/ai-build")
    assert built.status_code == 201, built.text
    cards = signed_in.get(f"{API}/books/{book_id}/assets").json()
    assert len(cards) >= 1
    first = cards[0]
    assert ai_build.PENDING_MARKER not in first["content"]["markdown"]

    # 3. Retry a single card via POST /assets/{id}/ai-rewrite
    rewritten = signed_in.post(f"{API}/assets/{first['id']}/ai-rewrite")
    assert rewritten.status_code == 200, rewritten.text
    assert rewritten.json()["version"] > first["version"]

    # 4. When AI is turned off, both endpoints return 503 AI_UNAVAILABLE
    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = False
        db.commit()
    assert signed_in.post(f"{API}/books/{book_id}/ai-build").status_code == 503
    assert signed_in.post(f"{API}/assets/{first['id']}/ai-rewrite").status_code == 503


def test_ai_build_append_with_file_keeps_existing_and_places_below(signed_in: TestClient) -> None:
    up = _upload(signed_in, "algebra.md", DOC_MD, mode="new_book", ai_build="true").json()
    book_id = up["book"]["id"]
    before_assets = signed_in.get(f"{API}/books/{book_id}/assets").json()
    before_ids = {a["id"] for a in before_assets}
    before_board = signed_in.get(f"{API}/books/{book_id}").json().get("board") or {}
    before_pos = before_board.get("positions") or {}
    max_bottom = max(
        float(before_pos[str(a["id"])]["y"]) + float(before_pos[str(a["id"])]["h"])
        for a in before_assets
        if str(a["id"]) in before_pos
    )

    sup = signed_in.post(
        f"{API}/books/{book_id}/ai-build",
        json={"mode": "append", "instruction": "Bổ sung bài tập chương 2"},
    )
    assert sup.status_code == 201, sup.text
    added = sup.json()
    assert len(added) >= 1
    assert added[0]["created_by"] == "ai_chat"

    after_assets = signed_in.get(f"{API}/books/{book_id}/assets").json()
    assert len(after_assets) == len(before_assets) + len(added)
    assert before_ids.issubset({a["id"] for a in after_assets})

    after_board = signed_in.get(f"{API}/books/{book_id}").json().get("board") or {}
    after_pos = after_board.get("positions") or {}
    for new_card in added:
        pos = after_pos.get(str(new_card["id"]))
        assert pos is not None
        assert float(pos["y"]) >= max_bottom


def test_ai_build_append_manual_book_without_file(signed_in: TestClient) -> None:
    book = signed_in.post(f"{API}/books", json={"name": "Sổ ghi chú thủ công"}).json()
    book_id = book["id"]

    # Completely empty manual book + empty prompt -> 422
    empty_res = signed_in.post(
        f"{API}/books/{book_id}/ai-build",
        json={"mode": "append", "instruction": ""},
    )
    assert empty_res.status_code == 422

    # Add a manual card (no uploaded file), then supplement with empty prompt -> 201
    manual = signed_in.post(
        f"{API}/books/{book_id}/assets",
        json={
            "title": "Định nghĩa đạo hàm",
            "content": {"format": "text", "markdown": "f'(x) = lim (f(x+h)-f(x))/h"},
        },
    ).json()

    sup = signed_in.post(
        f"{API}/books/{book_id}/ai-build",
        json={"mode": "append", "instruction": ""},
    )
    assert sup.status_code == 201, sup.text
    added = sup.json()
    assert len(added) >= 1

    # Prompting for flashcards also creates valid flashcard asset without touching manual card
    fc_res = signed_in.post(
        f"{API}/books/{book_id}/ai-build",
        json={"mode": "append", "instruction": "Bổ sung flashcard công thức đạo hàm"},
    )
    assert fc_res.status_code == 201, fc_res.text
    assert fc_res.json()[0]["format"] == "flashcard"

    assets = signed_in.get(f"{API}/books/{book_id}/assets").json()
    assert any(a["id"] == manual["id"] for a in assets)

    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = False
        db.commit()
    assert (
        signed_in.post(
            f"{API}/books/{book_id}/ai-build",
            json={"mode": "append", "instruction": "Thêm ví dụ"},
        ).status_code
        == 503
    )
