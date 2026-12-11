"""Print the A17 win-rate table: how often AI's result beat the algorithm's, per algorithm and
confidence bucket. Usage: python -m eval.v2.referee_report [--algorithm A01]"""

import argparse

from src.db import SessionLocal
from src.referee import win_rates


def main() -> None:
    """Print the table from the database in DATABASE_URL (A17, WP02)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--algorithm", default=None, help="e.g. A01; all algorithms if omitted")
    args = parser.parse_args()
    with SessionLocal() as db:
        rows = win_rates(db, args.algorithm)
    if not rows:
        print("No referee checks logged yet.")
        return
    print("| Algorithm | Confidence | Asked | AI won | Win rate |")
    print("|---|---|---|---|---|")
    for r in rows:
        rate = "–" if r.win_rate is None else f"{r.win_rate:.0%}"
        print(
            f"| {r.algorithm} | {r.bucket_low:.1f}–{r.bucket_high:.1f} | {r.checked} | "
            f"{r.ai_wins} | {rate} |"
        )


if __name__ == "__main__":
    main()
