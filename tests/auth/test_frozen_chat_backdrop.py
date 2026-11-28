# FROZEN (Agent 3, approved 2026-11-28): change only with the lead's OK.
"""The aquarium scene behind the chat is an account setting, on by default (SET-07, v1.18)."""

import pytest
from fastapi.testclient import TestClient

from src.db import engine, init_db

API = "/api/v1"
URL = f"{API}/settings/study-preferences"


@pytest.mark.xfail(strict=True, reason="v1.18 chat_backdrop column not added yet")
def test_chat_backdrop_is_on_for_a_new_account(signed_in: TestClient):
    """A new account sees the chat scene (SET-07)."""
    assert signed_in.get(URL).json()["chat_backdrop"] is True


@pytest.mark.xfail(strict=True, reason="v1.18 chat_backdrop column not added yet")
def test_chat_backdrop_can_be_turned_off_and_on(signed_in: TestClient):
    """The switch is saved on the account, not only on the device (SET-07)."""
    assert signed_in.patch(URL, json={"chat_backdrop": False}).json()["chat_backdrop"] is False
    assert signed_in.get(URL).json()["chat_backdrop"] is False
    assert signed_in.patch(URL, json={"chat_backdrop": True}).json()["chat_backdrop"] is True


def test_chat_backdrop_null_is_refused(signed_in: TestClient):
    """null is not a value for an on/off switch (BUG-03 rule)."""
    res = signed_in.patch(URL, json={"chat_backdrop": None})
    assert res.status_code == 422


@pytest.mark.xfail(strict=True, reason="v1.18 chat_backdrop column not added yet")
def test_an_older_database_gets_the_column_switched_on(signed_in: TestClient):
    """A database made before v1.18 gains the column on start, existing accounts on (SET-07)."""
    with engine.begin() as conn:
        columns = [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(study_preferences)")]
        if "chat_backdrop" in columns:
            conn.exec_driver_sql("ALTER TABLE study_preferences DROP COLUMN chat_backdrop")
    init_db()
    assert signed_in.get(URL).json()["chat_backdrop"] is True
