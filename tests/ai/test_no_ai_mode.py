"""No-AI mode (v2 decision D10, WP02): the account switch turns every AI call off for the whole
request, so every feature takes its algorithm path; the switch is saved through PATCH /auth/me."""

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from src.ai.llm import DisabledClient, LLMError, get_llm
from src.ai.mode import ai_available, ai_off, no_ai
from src.auth.deps import current_user
from src.main import app
from src.models.schemas import RouteDecision

API = "/api/v1"


def test_get_llm_is_disabled_inside_no_ai():
    with no_ai():
        client = get_llm()
        assert isinstance(client, DisabledClient)
        with pytest.raises(LLMError) as err:
            client.generate_text("sys", "hi")
        assert err.value.code == "LLM_UNAVAILABLE"
        with pytest.raises(LLMError):
            client.generate_json("sys", "hi", RouteDecision)
        assert not ai_available()
    assert not isinstance(get_llm(), DisabledClient)  # back on outside the block
    assert ai_available()


def test_ai_available_follows_the_student():
    class Student:
        ai_enabled = False

    assert not ai_available(Student())
    assert ai_available(None)


def test_switch_is_saved_and_returned(signed_in: TestClient):
    assert signed_in.get(f"{API}/auth/me").json()["ai_enabled"] is True
    res = signed_in.patch(f"{API}/auth/me", json={"ai_enabled": False})
    assert res.status_code == 200 and res.json()["ai_enabled"] is False
    assert signed_in.get(f"{API}/auth/me").json()["ai_enabled"] is False
    assert signed_in.patch(f"{API}/auth/me", json={"ai_enabled": None}).status_code == 422


@pytest.fixture
def probe():
    """A throwaway route that reports what get_llm() gives inside a signed-in request."""

    def route(user=Depends(current_user)) -> dict:
        return {"off": ai_off(), "client": get_llm().name}

    app.add_api_route("/api/v1/_test/ai-mode", route, methods=["GET"])
    yield
    app.router.routes = [
        r for r in app.router.routes if getattr(r, "path", "") != "/api/v1/_test/ai-mode"
    ]


def test_switch_applies_to_the_whole_request(signed_in: TestClient, probe):
    on = signed_in.get(f"{API}/_test/ai-mode").json()
    assert on == {"off": False, "client": "stub"}
    signed_in.patch(f"{API}/auth/me", json={"ai_enabled": False})
    off = signed_in.get(f"{API}/_test/ai-mode").json()
    assert off == {"off": True, "client": "no-ai"}
