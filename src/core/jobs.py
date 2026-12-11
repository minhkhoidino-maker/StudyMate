"""Lazy jobs (v2 decision D8, ADR 0005 kept): work that "runs on its own" runs on the student's
next request instead of in a worker.

Modules register a job with `@register("name", every=timedelta(...))`; `run_due(db, user)` runs
the jobs that are due for that student. The app calls it from `GET /notifications`, which the
frontend polls about once a minute (the same lazy pattern as today's reminders), and any route
may call it too. Jobs must be idempotent: the "last run" guard is in memory, so a restart may
run a job once more. A failing job is logged and never breaks the request.

Examples to come (WPs): trash purge after 30 days (WP03), lecture rebuild after a change (WP14),
next Quiz session prepared (WP15), unlinked-task retry (WP12), weekly replan (WP11).
"""

import logging
import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from src.db import utcnow
from src.models.tables import UserRow

log = logging.getLogger("studymate.jobs")

Job = Callable[[Session, UserRow, datetime], None]

_jobs: dict[str, tuple[Job, timedelta]] = {}
_last_run: dict[tuple[int, str], datetime] = {}
_done_on: dict[tuple[int, str], date] = {}
_lock = threading.Lock()


def register(name: str, every: timedelta) -> Callable[[Job], Job]:
    """Decorator: run `fn(db, user, now)` at most once per `every` for each student (D8)."""

    def wrap(fn: Job) -> Job:
        _jobs[name] = (fn, every)
        return fn

    return wrap


def registered() -> list[str]:
    """Names of the registered jobs (for tests and the health check)."""
    return sorted(_jobs)


def _claim(user_id: int, name: str, every: timedelta, now: datetime) -> bool:
    """True (and mark it run) when the job is due for this student."""
    with _lock:
        last = _last_run.get((user_id, name))
        if last is not None and now - last < every:
            return False
        _last_run[(user_id, name)] = now
        return True


def run_due(db: Session, user: UserRow, now: datetime | None = None) -> list[str]:
    """Run every job that is due for `user`; return the names that ran (D8)."""
    now = now or utcnow()
    ran: list[str] = []
    for name, (fn, every) in list(_jobs.items()):
        if not _claim(user.id, name, every, now):
            continue
        if _run(db, user, name, fn, now):
            ran.append(name)
    return ran


def _run(db: Session, user: UserRow, name: str, fn: Job, now: datetime) -> bool:
    try:
        fn(db, user, now)
        return True
    except Exception:  # noqa: BLE001 - a lazy job must never break the request
        db.rollback()
        log.exception("lazy job %s failed for user %s", name, user.id)
        return False


def run_one(db: Session, user: UserRow, name: str) -> None:
    """Run one job now if it is due: a page that shows its result does not wait for the poll."""
    fn, every = _jobs[name]
    now = utcnow()
    if _claim(user.id, name, every, now):
        _run(db, user, name, fn, now)


def done_today(user_id: int, name: str, today: date) -> bool:
    """For a job that does its work once per local day: is today's work done?"""
    return _done_on.get((user_id, name)) == today


def mark_day(user_id: int, name: str, today: date) -> None:
    """Today's work of `name` is done for this student (see `done_today`)."""
    _done_on[(user_id, name)] = today


def reset(clear_jobs: bool = False) -> None:
    """Forget every "last run" (tests); `clear_jobs` also drops the registered jobs."""
    with _lock:
        _last_run.clear()
        _done_on.clear()
        if clear_jobs:
            _jobs.clear()
