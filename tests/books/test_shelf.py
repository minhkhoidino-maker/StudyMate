"""Multi-wing 3D bookshelf placement (Concept 1: Gallery Wings, >25 Books auto-overflow)."""

from fastapi.testclient import TestClient

API = "/api/v1"


def make_book(client: TestClient, name: str) -> dict:
    res = client.post(f"{API}/books", json={"name": name})
    assert res.status_code == 201, res.text
    return res.json()


def test_overflow_beyond_25_books_opens_second_wing(signed_in: TestClient) -> None:
    created = [make_book(signed_in, f"Book {i:02d}") for i in range(1, 28)]
    assert len(created) == 27

    res = signed_in.get(f"{API}/books/shelf")
    assert res.status_code == 200, res.text
    layout = res.json()

    assert layout["slots_per_wing"] == 25
    assert layout["wing_count"] == 2
    assert len(layout["placements"]) == 27

    coords = [(p["deck"], p["bay"], p["slot"]) for p in layout["placements"]]
    assert len(set(coords)) == 27
    wing_0 = [p for p in layout["placements"] if p["deck"] == 0]
    wing_1 = [p for p in layout["placements"] if p["deck"] == 1]
    assert len(wing_0) == 25
    assert len(wing_1) == 2


def test_move_and_swap_across_wings_persists(signed_in: TestClient) -> None:
    b1 = make_book(signed_in, "Algorithms")
    b2 = make_book(signed_in, "Operating Systems")

    # Move b1 to Wing III (deck=2), Bay 4 (bay=3), Slot 5 (slot=4)
    move_res = signed_in.patch(
        f"{API}/books/shelf",
        json={"placements": [{"book_id": b1["id"], "deck": 2, "bay": 3, "slot": 4}]},
    )
    assert move_res.status_code == 200, move_res.text
    layout = move_res.json()
    assert layout["wing_count"] == 3
    by_id = {p["book_id"]: p for p in layout["placements"]}
    assert (by_id[b1["id"]]["deck"], by_id[b1["id"]]["bay"], by_id[b1["id"]]["slot"]) == (2, 3, 4)

    # Swap b2 onto b1's slot (implicit swap relocates b1 to b2's former slot)
    b2_old = (by_id[b2["id"]]["deck"], by_id[b2["id"]]["bay"], by_id[b2["id"]]["slot"])
    swap_res = signed_in.patch(
        f"{API}/books/shelf",
        json={"placements": [{"book_id": b2["id"], "deck": 2, "bay": 3, "slot": 4}]},
    )
    assert swap_res.status_code == 200, swap_res.text
    by_id2 = {p["book_id"]: p for p in swap_res.json()["placements"]}
    p_b2 = by_id2[b2["id"]]
    assert (p_b2["deck"], p_b2["bay"], p_b2["slot"]) == (2, 3, 4)
    p_b1 = by_id2[b1["id"]]
    assert (p_b1["deck"], p_b1["bay"], p_b1["slot"]) == b2_old

    # Subsequent GET /books/shelf returns the persisted coordinates
    shelf_res = signed_in.get(f"{API}/books/shelf")
    assert shelf_res.status_code == 200
    by_id3 = {p["book_id"]: p for p in shelf_res.json()["placements"]}
    p_b2_after = by_id3[b2["id"]]
    assert (p_b2_after["deck"], p_b2_after["bay"], p_b2_after["slot"]) == (2, 3, 4)


def test_whiteboard_patch_preserves_shelf_position(signed_in: TestClient) -> None:
    b = make_book(signed_in, "Linear Algebra")
    res = signed_in.patch(
        f"{API}/books/shelf",
        json={"placements": [{"book_id": b["id"], "deck": 1, "bay": 2, "slot": 3}]},
    )
    assert res.status_code == 200

    # Updating whiteboard positions without `shelf` keeps shelf intact
    patch_res = signed_in.patch(
        f"{API}/books/{b['id']}",
        json={"board": {"positions": {}, "clusters": []}},
    )
    assert patch_res.status_code == 200
    shelf_res = signed_in.get(f"{API}/books/shelf")
    assert shelf_res.status_code == 200
    by_id = {p["book_id"]: p for p in shelf_res.json()["placements"]}
    assert (by_id[b["id"]]["deck"], by_id[b["id"]]["bay"], by_id[b["id"]]["slot"]) == (1, 2, 3)


def test_shelf_validation_and_isolation(signed_in: TestClient) -> None:
    b1 = make_book(signed_in, "Book A")
    b2 = make_book(signed_in, "Book B")

    # Duplicate target slot -> 422
    dup = signed_in.patch(
        f"{API}/books/shelf",
        json={
            "placements": [
                {"book_id": b1["id"], "deck": 0, "bay": 0, "slot": 0},
                {"book_id": b2["id"], "deck": 0, "bay": 0, "slot": 0},
            ]
        },
    )
    assert dup.status_code == 422
    assert dup.json()["error"]["code"] == "VALIDATION_ERROR"

    # Another user cannot move signed_in's book -> 404
    other = TestClient(signed_in.app)
    assert (
        other.post(
            f"{API}/auth/signup",
            json={
                "name": "Other",
                "email": "shelf_other@example.com",
                "password": "secret123",
                "confirm_password": "secret123",
            },
        ).status_code
        == 201
    )
    forbidden = other.patch(
        f"{API}/books/shelf",
        json={"placements": [{"book_id": b1["id"], "deck": 0, "bay": 0, "slot": 1}]},
    )
    assert forbidden.status_code == 404
    assert forbidden.json()["error"]["code"] == "NOT_FOUND"
