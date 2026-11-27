"""Seed data for demos (ACC-08).

    python -m src.seed --demo         # (re)create the read-only demo student; rerun nightly
    python -m src.seed --drop-shared  # once, after a backup: delete the old shared library
    python -m src.seed --reprocess docx  # once: re-read every DOCX into ~3000-character pages

Course files come from eval/corpus/ (original notes written for this project, CC BY 4.0), so the
demo and the retrieval benchmark use the same documents.
"""

import argparse
import shutil
import uuid
from pathlib import Path

from sqlalchemy import select

from src.auth.account import DEMO_EMAIL
from src.auth.guest_seed import seed_guest_data
from src.auth.service import new_preferences
from src.core.config import get_settings
from src.core.security import hash_password, new_token
from src.db import SessionLocal, init_db
from src.exams import service as exams
from src.library.service import delete_shared_files, process_file, reprocess_files
from src.models.schemas import ExamCreate, FileStatus
from src.models.tables import (
    ChunkRow,
    CourseRow,
    NotificationPreferencesRow,
    QuestionRow,
    StoredFileRow,
    UserRow,
)
from src.planner import service as planner
from src.retrieval.search import remove_chunks

CORPUS = Path(__file__).resolve().parent.parent / "eval" / "corpus"
COURSE_OF_FILE = {"ct-": "CSC10014", "pt-": "CSC10002"}  # file prefix -> demo course code


def _store(path: Path, user_id: int, course_id: int | None) -> int:
    """Copy a corpus file into UPLOAD_DIR, create its row and process it synchronously."""
    folder = get_settings().UPLOAD_DIR / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{uuid.uuid4().hex}{path.suffix}"
    shutil.copyfile(path, target)
    with SessionLocal() as db:
        row = StoredFileRow(
            user_id=user_id,
            course_id=course_id,
            name=path.name,
            file_type=path.suffix.lstrip("."),
            size_bytes=target.stat().st_size,
            storage_path=str(target),
            status=FileStatus.processing.value,
        )
        db.add(row)
        db.commit()
        file_id = row.id
    process_file(file_id)
    return file_id


def _delete_user_files(db, user_id: int) -> None:
    files = list(db.scalars(select(StoredFileRow).where(StoredFileRow.user_id == user_id)))
    chunks = list(db.scalars(select(ChunkRow).where(ChunkRow.file_id.in_([f.id for f in files]))))
    remove_chunks(db, chunks)
    for f in files:
        Path(f.storage_path).unlink(missing_ok=True)


def seed_demo() -> None:
    """Recreate the demo student with courses, tasks, free time, files, a plan and an exam."""
    with SessionLocal() as db:
        old = db.scalar(select(UserRow).where(UserRow.is_demo.is_(True)))
        if old is not None:
            _delete_user_files(db, old.id)
            db.delete(old)
            db.commit()
        user = UserRow(
            name="Minh (demo)",
            email=DEMO_EMAIL,
            password_hash=hash_password(new_token()),  # nobody signs in with a password
            language="vi",
            onboarding_done=True,
            is_demo=True,
            study_goal="Pass the midterms with a steady weekly routine",
            weekly_target_hours=15,
        )
        db.add(user)
        db.flush()
        db.add(new_preferences(user.id))
        db.add(NotificationPreferencesRow(user_id=user.id))
        seed_guest_data(db, user)
        db.commit()
        user_id = user.id
        courses = {
            c.code: c.id for c in db.scalars(select(CourseRow).where(CourseRow.user_id == user_id))
        }

    file_ids = []
    for path in sorted(CORPUS.glob("*.md")):
        code = next(
            (c for prefix, c in COURSE_OF_FILE.items() if path.name.startswith(prefix)), None
        )
        file_ids.append(_store(path, user_id, courses.get(code)))

    with SessionLocal() as db:
        user = db.get(UserRow, user_id)
        plan = planner.generate_plan(db, user)
        planner.accept_plan(db, user, plan.id)
        recursion = [
            f
            for f in db.scalars(select(StoredFileRow).where(StoredFileRow.id.in_(file_ids)))
            if f.name.startswith("pt-")
        ]
        if recursion:
            body = ExamCreate(
                title="Recursion check",
                course_id=courses.get("CSC10002"),
                source_file_ids=[recursion[0].id],
                settings={"num_questions": 5, "types": ["multiple_choice", "true_false"]},
            )
            exam = exams.create_exam(db, user, body)
            exams.publish_exam(db, user, exam.id)
            attempt = exams.start_attempt(db, user, exam.id)
            first = db.scalars(
                select(QuestionRow)
                .where(QuestionRow.exam_id == exam.id)
                .order_by(QuestionRow.position)
            ).first()
            from src.models.schemas import AnswerSubmit

            exams.save_answer(
                db,
                user,
                attempt.id,
                AnswerSubmit(question_id=first.id, answer=first.correct_answer),
            )
            exams.submit_attempt(db, user, attempt.id)
    print(f"Demo student ready (user id {user_id}). Use the 'Try the demo' button.")


def drop_shared() -> None:
    """Delete the old shared course library once; LIB-11 was dropped (ADR 0015)."""
    with SessionLocal() as db:
        deleted = delete_shared_files(db)
    print(f"Shared library: {deleted} file(s) deleted.")


def main() -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--demo", action="store_true", help="recreate the read-only demo student")
    parser.add_argument(
        "--drop-shared",
        action="store_true",
        help="once, after a backup: delete the old shared course library (ADR 0015)",
    )
    parser.add_argument(
        "--reprocess",
        choices=["docx", "pdf", "pptx", "txt", "md"],
        help="process every ready file of this type again, keeping exam question sources",
    )
    args = parser.parse_args()
    if not (args.demo or args.drop_shared or args.reprocess):
        parser.print_help()
        return
    init_db()
    if args.drop_shared:
        drop_shared()
    if args.reprocess:
        count = reprocess_files(args.reprocess)
        print(f"Processed {count} {args.reprocess} file(s) again.")
    if args.demo:
        seed_demo()


if __name__ == "__main__":
    main()
