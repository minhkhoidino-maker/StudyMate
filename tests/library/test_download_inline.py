"""The viewer shows PDFs and photos in the page instead of saving them (LIB-07).

A download sent as `Content-Disposition: attachment` is saved by the browser, so the viewer's
"Original" frame stayed empty (bug reported 2026-11-29).
"""

import io

from fastapi.testclient import TestClient
from pypdf import PdfWriter

API = "/api/v1"


def _pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _upload(client: TestClient, name: str, data: bytes, mime: str) -> int:
    res = client.post(f"{API}/files", files={"file": (name, data, mime)})
    assert res.status_code == 202, res.text
    return res.json()["id"]


def test_pdf_is_inline_only_when_the_viewer_asks(signed_in: TestClient) -> None:
    """`?inline=true` shows the PDF; the plain link still downloads it."""
    file_id = _upload(signed_in, "slides.pdf", _pdf(), "application/pdf")
    shown = signed_in.get(f"{API}/files/{file_id}/download?inline=true")
    assert shown.status_code == 200
    assert shown.headers["content-disposition"].startswith("inline")
    assert shown.headers["content-type"] == "application/pdf"
    saved = signed_in.get(f"{API}/files/{file_id}/download")
    assert saved.headers["content-disposition"].startswith("attachment")


def test_other_types_stay_attachments(signed_in: TestClient) -> None:
    """Only PDFs and photos are shown inline; text and Office files are always saved."""
    file_id = _upload(signed_in, "note.txt", b"hello world", "text/plain")
    res = signed_in.get(f"{API}/files/{file_id}/download?inline=true")
    assert res.headers["content-disposition"].startswith("attachment")


def test_inline_still_checks_the_owner(signed_in: TestClient) -> None:
    """Another account gets 404 with or without inline (AGENTS.md 5.2)."""
    file_id = _upload(signed_in, "slides.pdf", _pdf(), "application/pdf")
    signed_in.cookies.clear()
    body = {
        "name": "Bao",
        "email": "bao@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    }
    assert signed_in.post(f"{API}/auth/signup", json=body).status_code in (200, 201)
    assert signed_in.get(f"{API}/files/{file_id}/download?inline=true").status_code == 404
