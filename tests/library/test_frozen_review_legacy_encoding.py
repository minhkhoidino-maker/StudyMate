"""Review #14: legacy-encoded Vietnamese text (cp1258) is text, not a binary file."""

import unicodedata

from fastapi.testclient import TestClient

from tests.library.test_frozen_code_and_diagrams import _chunks, _upload


def _cp1258(text: str) -> bytes:
    """What an old Vietnamese editor wrote: precomposed letters where the page has them, else a
    base letter plus a combining tone mark."""
    tones = {chr(c) for c in (0x300, 0x301, 0x303, 0x309, 0x323)}  # the marks cp1258 combines
    out = bytearray()
    for char in text:
        parts = unicodedata.normalize("NFD", char)
        tone = "".join(c for c in parts if c in tones)
        letter = unicodedata.normalize("NFC", "".join(c for c in parts if c not in tones))
        out += (letter + tone).encode("cp1258")
    return bytes(out)


VI = "Xin chào các bạn, đây là bài giảng về đệ quy và con trỏ. " * 20


def test_cp1258_text_is_accepted_and_stored_as_utf8(signed_in: TestClient) -> None:
    res = signed_in.post(
        "/api/v1/files",
        files={"file": ("bai.txt", _cp1258(VI), "text/plain")},
    )
    assert res.status_code == 202, res.text
    file = signed_in.get(f"/api/v1/files/{res.json()['id']}").json()
    assert file["status"] == "ready"
    assert any("đây là bài giảng" in c.text for c in _chunks(file["id"]))


def test_utf8_with_bom_is_accepted(signed_in: TestClient) -> None:
    file = _upload(signed_in, "bom.md", VI.encode("utf-8-sig"), "text/markdown")
    assert file["status"] == "ready"
    assert not any("﻿" in c.text for c in _chunks(file["id"]))


def test_a_nul_byte_still_means_binary(signed_in: TestClient) -> None:
    res = signed_in.post(
        "/api/v1/files", files={"file": ("fake.txt", b"abc\x00\x01\x02def" * 50, "text/plain")}
    )
    assert res.status_code == 415
