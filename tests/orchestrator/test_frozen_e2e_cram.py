"""E2E-08: when cram mode falls back, the student sees a clean question, never raw file text."""

from fastapi.testclient import TestClient

API = "/api/v1"
MD = (
    "# Đạo hàm\n\nĐạo hàm của hàm số y = f(x) tại điểm x0 là giới hạn của tỉ số giữa số gia của "
    "hàm số và số gia của đối số khi số gia của đối số tiến tới 0. Đạo hàm của x^n là n x^(n-1). "
    "Đạo hàm của một tổng bằng tổng các đạo hàm."
)


def test_fallback_cram_shows_a_clean_question_not_the_file_text(signed_in: TestClient) -> None:
    files = {"file": ("dao_ham.md", MD.encode(), "text/markdown")}
    file_id = signed_in.post(f"{API}/files", files=files).json()["id"]
    body = signed_in.post(
        f"{API}/chat",
        json={"text": "mai thi rồi, ôn giúp mình phần này", "attached_file_ids": [file_id]},
    ).json()
    assert "protocol:cram_review" in body["checks_passed"]
    assert "..." not in body["text"] and "#" not in body["text"]
    assert "giới hạn của tỉ số" not in body["text"]
    title = body["parts"][0]["title"]
    assert title == "Đạo hàm"
    assert "#" not in title and len(title.split()) <= 8


def test_a_question_about_the_topic_is_not_a_leak() -> None:
    from src.safeguards import protocol_checks as pc

    expected = "Đạo hàm của hàm số tại một điểm là giới hạn của tỉ số giữa số gia của hàm số"
    ask = "Hãy nêu định nghĩa đạo hàm tại một điểm?"
    assert "no_leak" not in pc.check_cram_turn(ask, "ask", None, "vi", False, expected=expected)
