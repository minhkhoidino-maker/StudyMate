"""Review #9: only the revisit offer's own "decline" chip declines a revisit (CHT-17)."""

from fastapi.testclient import TestClient

from tests.orchestrator.protocol_helpers import chat


def test_a_decline_value_from_another_part_is_not_a_revisit_decline(
    signed_in: TestClient,
) -> None:
    res = chat(
        signed_in,
        "giải thích đệ quy là gì",
        choice={"part_id": "diagnostic", "value": "decline"},
    )
    assert "revisit_declined" not in res["checks_passed"]


def test_the_revisit_offers_own_decline_still_works(signed_in: TestClient) -> None:
    res = chat(signed_in, "Không, cảm ơn", choice={"part_id": "rv", "value": "decline"})
    assert "revisit_declined" in res["checks_passed"]
