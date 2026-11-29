"""A question the attached file does not cover gets a labelled general answer, not the file's
first pages as sources (CHT-01, CHT-07, 2026-11-29 test G4: "Định lý Pythagore là gì?" with an
OOP lecture attached got six OOP source chips and no answer)."""

from src.orchestrator.messages import msg
from tests.orchestrator.test_teaching import _chat, _upload

OOP = (
    "Lớp (class) là kiểu dữ liệu do người lập trình định nghĩa. Đối tượng (object) là một biến "
    "có kiểu là lớp. Lớp Fraction có hai thuộc tính tử số và mẫu số."
)


def test_an_off_file_question_has_no_file_sources(signed_in) -> None:
    file_id = _upload(signed_in, "oop.txt", OOP)
    body = _chat(signed_in, "Định lý Pythagore là gì?", attached_file_ids=[file_id])
    assert body["sources"] == []
    assert body["text"].startswith(msg("not_from_files", "vi"))


def test_a_request_about_the_file_still_reads_its_start(signed_in) -> None:
    file_id = _upload(signed_in, "oop.txt", OOP)
    body = _chat(signed_in, "tóm tắt file này giúp mình", attached_file_ids=[file_id])
    assert {s["file_id"] for s in body["sources"]} == {file_id}
