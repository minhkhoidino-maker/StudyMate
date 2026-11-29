"""OpenDocument slides (.odp) are read like pptx (LIB-01, LIB-02, schema v1.22; 2026-11-29 chat
test G7: a LibreOffice lecture was refused with 415)."""

import io
import time
import zipfile

from fastapi.testclient import TestClient

API = "/api/v1"
NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"'
)


def _odp(slides: list[tuple[str, str, str]]) -> bytes:
    pages = "".join(
        f'<draw:page draw:name="p{i}"><draw:frame><draw:text-box><text:h>{title}</text:h>'
        f"<text:list><text:list-item><text:p>{body}</text:p></text:list-item></text:list>"
        f"</draw:text-box></draw:frame>"
        f"<presentation:notes><draw:frame><draw:text-box><text:p>{notes}</text:p>"
        f"</draw:text-box></draw:frame></presentation:notes></draw:page>"
        for i, (title, body, notes) in enumerate(slides, 1)
    )
    content = (
        f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {NS}><office:body>'
        f"<office:presentation>{pages}</office:presentation></office:body>"
        f"</office:document-content>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.presentation")
        z.writestr("content.xml", content)
    return out.getvalue()


def _upload(client: TestClient, name: str, data: bytes) -> dict:
    res = client.post(f"{API}/files", files={"file": (name, data, "application/octet-stream")})
    assert res.status_code == 202, res.text
    file_id = res.json()["id"]
    for _ in range(50):
        row = client.get(f"{API}/files/{file_id}").json()
        if row["status"] != "processing":
            return row
        time.sleep(0.1)
    return row


def test_odp_slides_become_pages_with_their_notes(signed_in: TestClient) -> None:
    data = _odp(
        [
            ("Môi trường là gì?", "Các yếu tố tự nhiên và nhân tạo", "Hỏi lớp một ví dụ"),
            ("Phát triển bền vững", "Ba trụ cột: kinh tế, xã hội, môi trường", "Nhắc SDGs"),
        ]
    )
    row = _upload(signed_in, "moi-truong.odp", data)
    assert row["status"] == "ready" and row["page_count"] == 2
    page = signed_in.get(f"{API}/files/{row['id']}/pages/2").json()
    assert "Phát triển bền vững" in page["text"] and "Ba trụ cột" in page["text"]
    assert "Nhắc SDGs" in page["text"]


def test_a_broken_odp_fails_with_retry_not_a_crash(signed_in: TestClient) -> None:
    row = _upload(signed_in, "hong.odp", b"not a zip at all")
    assert row["status"] == "failed"
