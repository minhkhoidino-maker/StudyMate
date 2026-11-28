"""Retrieval benchmark (R8, LIB-06). Run from the project root:

    python -m eval.run_retrieval                  # LLM_PROVIDER from .env (stub = keywords only)
    python -m eval.run_retrieval --label hybrid

Loads eval/corpus/*.md into a throwaway database (same parser, chunker and index as the app),
runs every query in eval/cases/retrieval.jsonl and checks whether the expected file AND page come
back. Metrics: hit@3, MRR@10, per language. Writes eval/results/retrieval-<date>-<label>.json.
Never edit result files by hand.
"""

import argparse
import json
import os
import shutil
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from eval import configure_console

ROOT = Path(__file__).parent
CASES = ROOT / "cases" / "retrieval.jsonl"
CORPUS = ROOT / "corpus"
RESULTS = ROOT / "results"
TOP_K = 10


def main() -> None:
    """Build the index, run the queries, print and save the metrics."""
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    args = parser.parse_args()

    tmp = tempfile.mkdtemp(prefix="studymate-ret-")
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/eval.db"
    os.environ["UPLOAD_DIR"] = f"{tmp}/uploads"

    from src.core.config import get_settings
    from src.db import SessionLocal, init_db
    from src.library.service import process_file
    from src.models.tables import StoredFileRow, UserRow
    from src.retrieval.search import search

    init_db()
    # The corpus belongs to one benchmark student: search reads only the student's own files
    # (no shared library since ADR 0015).
    with SessionLocal() as db:
        student = UserRow(name="Benchmark", email="benchmark@example.invalid", password_hash="-")
        db.add(student)
        db.commit()
        student_id = student.id
    upload_dir = Path(os.environ["UPLOAD_DIR"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    names = {}
    for path in sorted(CORPUS.glob("*.md")):
        target = upload_dir / path.name
        shutil.copyfile(path, target)
        with SessionLocal() as db:
            row = StoredFileRow(
                user_id=student_id,
                name=path.name,
                file_type="md",
                size_bytes=target.stat().st_size,
                storage_path=str(target),
            )
            db.add(row)
            db.commit()
            names[row.id] = path.name
        process_file(row.id)

    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line]
    rows = []
    with SessionLocal() as db:
        for case in cases:
            hits = search(db, user_id=student_id, query=case["query"], top_k=TOP_K)
            rank = next(
                (
                    i + 1
                    for i, h in enumerate(hits)
                    if h.file_name == case["file"] and h.page == case["page"]
                ),
                None,
            )
            rows.append(
                {
                    "id": case["id"],
                    "lang": case["lang"],
                    "rank": rank,
                    "top": [f"{h.file_name}#p{h.page} ({h.score})" for h in hits[:3]],
                }
            )

    def metrics(subset: list[dict]) -> dict:
        n = len(subset) or 1
        return {
            "n": len(subset),
            "hit@3": round(sum(1 for r in subset if r["rank"] and r["rank"] <= 3) / n, 3),
            "mrr@10": round(sum(1 / r["rank"] for r in subset if r["rank"]) / n, 3),
        }

    by_lang = defaultdict(list)
    for r in rows:
        by_lang[r["lang"]].append(r)
    report = {
        "provider": get_settings().LLM_PROVIDER,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "chunk_chars": get_settings().CHUNK_CHARS,
        "overall": metrics(rows),
        "by_lang": {lang: metrics(items) for lang, items in sorted(by_lang.items())},
        "misses": [r for r in rows if not r["rank"] or r["rank"] > 3],
        "rows": rows,
    }
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"retrieval-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"provider={report['provider']}  overall={report['overall']}")
    for lang, m in report["by_lang"].items():
        print(f"  {lang}: {m}")
    for miss in report["misses"]:
        print(f"  {miss['id']} ({miss['lang']}) rank={miss['rank']} top={miss['top'][:1]}")
    print(f"saved {out}")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
