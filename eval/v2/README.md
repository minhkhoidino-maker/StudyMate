# eval/v2 — benchmarks of the v2 algorithms

Every finished algorithm gets a small benchmark here (AI instruction in the vault: "each completed
function/feature/module/algorithm needs a benchmark along with the detailed limitations").
Never write a number in a report that a script here did not produce (the team rules).

## Report format (one Markdown file per algorithm, `eval/v2/reports/A<nn>.md`)
1. **What was measured** and on which data set (size, where it came from, VI/EN).
2. **Results table**: algorithm alone, AI alone (if run), referee.
3. **AI win rate per confidence bucket** — `python -m eval.v2.referee_report` (below).
4. **Limitations**: cases where it fails, with examples. Small data sets are fine; say so here.
5. **Test cases** added (file::name, what each proves).

## Tools
| Script | What it does |
|---|---|
| `python -m eval.v2.referee_report [--algorithm A01]` | Prints the A17 win-rate table (AI win share per algorithm × confidence bucket) from the database in `DATABASE_URL` |
| `python -m eval.v2.a13_split` | A13 File → Book: cuts at topic starts against two baselines, and the format of 26 snippets ([report](reports/A13.md)) |
| `python -m eval.v2.a01_measure` | A01 difficulty ranking against two baselines, and A21 fake notes caught ([report](reports/A01.md)) |
| `python -m eval.v2.a08_mastery` | A08 weak points and A21 luck checks on simulated learners, against the mean of the last 10 ([report](reports/A08.md)) |
| `python -m eval.v2.a07_questions [--show]` | A07 questions against the old rule builder, with a good / bad mark per question ([report](reports/A07.md)) |
| `python -m eval.v2.a05_planner [--seed 1]` | A05 planner against the one before WP10, with simulated students over three weeks ([report](reports/A05.md)) |
| `python -m eval.v2.a15_personas [--seed 1]` | A15 stars and A04 levels with simulated students ([report](reports/A15.md)) |
| `python -m eval.v2.a03_ocr` | A03 reading pictures: PaddleOCR + VietOCR against RapidOCR (needs `requirements-ocr.txt`) ([report](reports/A03.md)) |
| `python -m eval.v2.small_benchmarks` | A02, A06, A12, A14, A19, A22, A23 on small hand-made or simulated data ([report](reports/small_benchmarks.md)) |

## A17 AI referee (WP02) — status
- Tests: `tests/referee/test_referee.py` (skip above the threshold, confirmed, hard checks, shadow,
  margin, AI failure, No-AI, win-rate table).
- No accuracy benchmark yet: the referee has no data of its own; each algorithm's report adds its
  win-rate rows once it calls `referee.review`.
- **Limitations**: the "last run" of lazy jobs and the hard-tier budget are in memory (reset on
  restart); shadow results are stored but scoring them against real data is each algorithm's job;
  the margin (5 %) and threshold (0.6) are starting values, not tuned.
