"""A follow-up in a conversation keeps the files the last answer came from (CHT-07, 2026-11-29
test G2): "Mình chưa hiểu, giải thích dễ hơn" right after an answer from a matrix lecture was
answered in general, without the file and without citations."""

from tests.orchestrator.test_teaching import _chat, _upload

TEXT = (
    "Phép nhân hai ma trận: cho A cấp m x n và B cấp n x p, tích AB có cấp m x p. "
    "Phần tử dòng i cột j của AB bằng tổng các tích của dòng i của A với cột j của B. "
    "Phép nhân ma trận không có tính giao hoán."
)


def _files(body: dict) -> set[int]:
    return {s["file_id"] for s in body["sources"]}


def test_a_follow_up_is_answered_from_the_same_file(signed_in) -> None:
    file_id = _upload(signed_in, "nhan_ma_tran.txt", TEXT)
    first = _chat(signed_in, "phép nhân hai ma trận là gì", attached_file_ids=[file_id])
    assert _files(first) == {file_id}
    again = _chat(
        signed_in, "giải thích phép nhân ma trận dễ hơn", conversation_id=first["conversation_id"]
    )
    assert _files(again) == {file_id}


def test_a_new_conversation_does_not_take_old_files(signed_in) -> None:
    file_id = _upload(signed_in, "nhan_ma_tran.txt", TEXT)
    _chat(signed_in, "phép nhân hai ma trận là gì", attached_file_ids=[file_id])
    fresh = _chat(signed_in, "phép nhân hai ma trận là gì")
    assert fresh["sources"] == []
