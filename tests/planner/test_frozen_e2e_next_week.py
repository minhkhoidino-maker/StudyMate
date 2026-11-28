"""E2E-07: "next week" + weekday = that weekday of the next calendar week (Monday-start)."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from src.planner.quick_add import parse_fields

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PHRASES = [  # (text, weekday Monday=0)
    ("thứ Hai tuần sau", 0),
    ("thứ Sáu tuần sau", 4),
    ("thứ 7 tuần sau", 5),
    ("chủ nhật tuần sau", 6),
    ("next Wednesday", None),
]


@pytest.mark.parametrize("offset", range(7))
@pytest.mark.parametrize(("text", "weekday"), PHRASES[:4])
def test_weekday_of_next_calendar_week(offset, text, weekday):
    today = date(2026, 11, 28) + timedelta(days=offset)  # Saturday 28 Nov ... Friday 4 Dec
    now = datetime(today.year, today.month, today.day, 10, 0, tzinfo=TZ)
    got = parse_fields(f"nộp bài {text}", now)["deadline"].date()
    next_monday = today - timedelta(days=today.weekday()) + timedelta(days=7)
    assert got == next_monday + timedelta(days=weekday)


def test_saturday_friday_next_week_is_4_dec():
    now = datetime(2026, 11, 28, 10, 0, tzinfo=TZ)
    assert parse_fields("bài tập thứ Sáu tuần sau", now)["deadline"].date() == date(2026, 12, 4)
