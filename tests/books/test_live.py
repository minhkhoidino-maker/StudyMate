"""Live co-editing (v2 WP18): soft locks, pushed changes and the CRDT merge of Text boxes,
tested with two Python clients (the Yjs client comes with the new UI)."""

import base64

import pytest
from fastapi.testclient import TestClient
from pycrdt import Doc, Text
from starlette.websockets import WebSocketDisconnect

from src.books import live

API = "/api/v1"


def _user(client: TestClient, name: str) -> TestClient:
    other = TestClient(client.app)
    body = {"name": name, "email": f"{name.lower()}@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    return other


def _shared(owner: TestClient) -> tuple[int, int, TestClient, TestClient]:
    book = owner.post(f"{API}/books", json={"name": "Graphs"}).json()["id"]
    body = {"title": "BFS", "content": {"format": "text", "markdown": "BFS uses a queue."}}
    asset = owner.post(f"{API}/books/{book}/assets", json=body).json()["id"]
    editor, viewer = _user(owner, "Bo"), _user(owner, "Cy")
    for email, role in (("bo@example.com", "editor"), ("cy@example.com", "viewer")):
        res = owner.post(f"{API}/books/{book}/members", json={"email": email, "role": role})
        assert res.status_code == 201
    return book, asset, editor, viewer


def _until(ws, kind: str, limit: int = 20) -> dict:
    for _ in range(limit):
        msg = ws.receive_json()
        if msg["type"] == kind:
            return msg
    raise AssertionError(f"no {kind}")


def _update(text_before: str, edit) -> str:
    """A Yjs update made by a client that starts from the server's state."""
    doc = Doc()
    doc.apply_update(base64.b64decode(text_before))
    before = doc.get_state()
    edit(doc.get("markdown", type=Text))
    return base64.b64encode(doc.get_update(before)).decode()


def test_a_soft_lock_lets_one_member_edit_at_a_time(signed_in: TestClient) -> None:
    book, asset, editor, _ = _shared(signed_in)
    with signed_in.websocket_connect(f"{API}/books/{book}/live") as owner_ws, \
            editor.websocket_connect(f"{API}/books/{book}/live") as editor_ws:  # fmt: skip
        assert owner_ws.receive_json()["role"] == "owner"
        assert editor_ws.receive_json()["role"] == "editor"
        owner_ws.send_json({"type": "lock", "asset_id": asset})
        locked = _until(editor_ws, "locked")
        assert locked["asset_id"] == asset
        editor_ws.send_json({"type": "lock", "asset_id": asset})
        assert _until(editor_ws, "lock_refused")["asset_id"] == asset
        patch = {"content": {"format": "text", "markdown": "mine now"}}
        refused = editor.patch(f"{API}/assets/{asset}", json=patch)
        assert refused.status_code == 409 and refused.json()["error"]["code"] == "ASSET_LOCKED"
        owner_ws.send_json({"type": "unlock", "asset_id": asset})
        _until(editor_ws, "unlocked")
        assert editor.patch(f"{API}/assets/{asset}", json=patch).status_code == 200
        changed = _until(owner_ws, "asset_changed")  # pushed to the other member at once
        assert changed["asset_id"] == asset and changed["version"] == 2


def test_a_lock_without_heartbeat_ends(signed_in: TestClient) -> None:
    assert live.lock(1, 7, user_id=1, now=0)
    assert not live.lock(1, 7, user_id=2, now=10)
    assert live.lock(1, 7, user_id=2, now=live.LOCK_SECONDS + 1)  # expired
    assert live.holder(1, 7, now=live.LOCK_SECONDS + 2) == 2


def test_viewers_receive_but_cannot_send_and_outsiders_are_refused(
    signed_in: TestClient,
) -> None:
    book, asset, _, viewer = _shared(signed_in)
    with viewer.websocket_connect(f"{API}/books/{book}/live") as ws:
        assert ws.receive_json()["role"] == "viewer"
        ws.send_json({"type": "lock", "asset_id": asset})
        assert _until(ws, "error")["message"] == "Viewers cannot edit"
    outsider = _user(signed_in, "Eve")
    with pytest.raises(WebSocketDisconnect):
        with outsider.websocket_connect(f"{API}/books/{book}/live") as ws:
            ws.receive_json()


def test_two_members_edit_one_text_box_at_once_and_it_merges(signed_in: TestClient) -> None:
    book, asset, editor, _ = _shared(signed_in)
    url = f"{API}/books/{book}/live"
    with signed_in.websocket_connect(url) as a, editor.websocket_connect(url) as b:
        a.receive_json(), b.receive_json()
        a.send_json({"type": "crdt_sync", "asset_id": asset})
        state = _until(a, "crdt_state")["update"]
        b.send_json({"type": "crdt_sync", "asset_id": asset})
        assert _until(b, "crdt_state")["update"] == state
        first = _update(state, lambda t: t.insert(0, "Graph search: "))
        second = _update(state, lambda t: t.insert(len(str(t)), " DFS uses a stack."))
        a.send_json({"type": "crdt_update", "asset_id": asset, "update": first})
        b.send_json({"type": "crdt_update", "asset_id": asset, "update": second})
        seen_by_b = {_until(b, "crdt_update")["update"], _until(b, "crdt_update")["update"]}
        assert first in seen_by_b and second in seen_by_b  # each member gets both updates
        a.send_json({"type": "crdt_save", "asset_id": asset})
        saved = _until(b, "saved")
    text = signed_in.get(f"{API}/assets/{asset}").json()["content"]["markdown"]
    assert text == "Graph search: BFS uses a queue. DFS uses a stack."
    assert saved["version"] == 2
    versions = signed_in.get(f"{API}/assets/{asset}/versions").json()
    assert len(versions) == 2


def test_a_broken_update_is_refused(signed_in: TestClient) -> None:
    book, asset, _, _ = _shared(signed_in)
    with signed_in.websocket_connect(f"{API}/books/{book}/live") as ws:
        ws.receive_json()
        ws.send_json({"type": "crdt_update", "asset_id": asset, "update": "bm90IHlqcw=="})
        assert _until(ws, "error")["code"] == "VALIDATION_ERROR"
        ws.send_json({"type": "lock", "asset_id": 9999})
        assert _until(ws, "error")["code"] == "NOT_FOUND"
