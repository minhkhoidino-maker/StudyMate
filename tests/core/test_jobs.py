"""Lazy jobs (v2 decision D8, WP02): due jobs run on the student's next request, at most once per
interval per student; a failing job never breaks the request."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core import jobs
from src.db import engine, utcnow
from src.models.tables import UserRow


@pytest.fixture
def isolated_jobs():
    saved = dict(jobs._jobs)
    jobs.reset(clear_jobs=True)
    yield
    jobs.reset(clear_jobs=True)
    jobs._jobs.update(saved)


def _user(db: Session, email: str = "an@example.com") -> UserRow:
    row = UserRow(name="An", email=email, password_hash="x")
    db.add(row)
    db.flush()
    return row


def test_job_runs_once_per_interval(isolated_jobs):
    seen = []
    jobs.register("count", every=timedelta(hours=1))(lambda db, user, now: seen.append(user.id))
    now = utcnow()
    with Session(engine) as db:
        an, bo = _user(db), _user(db, "bo@example.com")
        assert jobs.run_due(db, an, now) == ["count"]
        assert jobs.run_due(db, an, now + timedelta(minutes=30)) == []  # not due yet
        assert jobs.run_due(db, bo, now) == ["count"]  # per student
        assert jobs.run_due(db, an, now + timedelta(hours=1)) == ["count"]
    assert seen == [an.id, bo.id, an.id]


def test_failing_job_is_logged_not_raised(isolated_jobs):
    def broken(db, user, now):
        raise RuntimeError("boom")

    ok = []
    jobs.register("broken", every=timedelta(minutes=1))(broken)
    jobs.register("ok", every=timedelta(minutes=1))(lambda db, user, now: ok.append(1))
    with Session(engine) as db:
        assert jobs.run_due(db, _user(db)) == ["ok"]
    assert ok == [1] and jobs.registered() == ["broken", "ok"]


def test_notification_poll_runs_due_jobs(isolated_jobs, signed_in: TestClient):
    seen = []
    jobs.register("poll", every=timedelta(minutes=5))(lambda db, user, now: seen.append(user.id))
    assert signed_in.get("/api/v1/notifications").status_code == 200
    assert signed_in.get("/api/v1/notifications").status_code == 200
    assert len(seen) == 1  # the second poll inside 5 minutes does not run it again
