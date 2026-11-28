"""E2E-10a: the deadline alert text names the real time left, not the threshold."""

from fastapi.testclient import TestClient

from tests.notifications.test_frozen_notifications import _alerts, _task


def test_three_day_alert_for_26_hours_does_not_say_3_days(signed_in: TestClient):
    _task(signed_in, hours=26)
    text = _alerts(signed_in)[0]["text"].split(":", 1)[1]
    assert "3" not in text
    assert "1" in text


def test_three_day_alert_for_60_hours_says_2_days(signed_in: TestClient):
    _task(signed_in, hours=60)
    text = _alerts(signed_in)[0]["text"].split(":", 1)[1]
    assert "2" in text and "3" not in text
