"""A23 notification timing (v2 WP20): Thompson sampling over the hours of the study window."""

import random
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.notifications import timing

ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


def test_opened_and_ignored_are_counted_per_local_hour() -> None:
    at_20 = datetime(2026, 12, 9, 13, tzinfo=UTC)  # 20:00 in Vietnam
    sent = [
        (at_20, at_20 + timedelta(minutes=5)),  # opened
        (at_20, None),  # ignored: more than 3 h ago
        (NOW - timedelta(hours=1), None),  # too recent to judge
    ]
    assert timing.beliefs(sent, NOW, ZONE) == {20: [1, 1], 18: [0, 0]}


def test_the_hour_that_works_wins_most_of_the_time() -> None:
    stats = {19: [20, 1], 8: [1, 20]}
    picks = [timing.pick_hour(stats, [8, 19], random.Random(n)) for n in range(200)]
    assert picks.count(19) > 180
    assert 8 in [timing.pick_hour({}, [8, 19], random.Random(n)) for n in range(20)]  # explores


def test_the_study_window_limits_the_hours() -> None:
    assert timing.window(time(18), time(21, 30)) == [18, 19, 20, 21]
    assert timing.window(None, None) == list(timing.DEFAULT_HOURS)
