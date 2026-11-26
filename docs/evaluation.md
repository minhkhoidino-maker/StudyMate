# Evaluation plan (R8)

Owner: member 5 (with each module owner for their benchmark). Rule: **every number in the report
comes from a script run whose result file is committed in `eval/results/`.** No hand-written metrics.

## Benchmarks

| Benchmark | File | Metric | Script | Status |
|---|---|---|---|---|
| Routing | `eval/cases/routing.jsonl` (75 cases, 40 vi / 35 en, all 9 routes; 9 from Hà's manual tests on 2026-11-25 (teach me, plan in words only, a quiz answer "c" with the chat history); 4 since the 2026-11-26 review ("đừng tạo / don't add" next to an action or exam, an answer-key request the LLM must decline); 5 web cases since ADR 0011; 4 more retrieval phrasings since the 2026-11-24 review ("slide của mình", "chapter 3"); 3 support cases since IDEA-004; 5 chat-action cases since ADR 0008; 9 decline incl. cheating / large off-topic tasks / injection, 6 general since ADR 0006) | accuracy, per-route recall + precision, per-language accuracy, confusion | `python -m eval.run_eval` | ✅ |
| Chat answer quality | `eval/cases/chat_quality.jsonl` (12 cases, 4 per explanation level, half with passages from `eval/corpus`) | pass rate against the chat protocol's pass table, per level, failures per rule | `python -m eval.run_quality` (`--no-protocol` = old prompts) | ✅ |
| Model comparison (IDEA-005) | the same 12 `chat_quality` cases, one model at a time through the student-key client | pass rate, errors (quota, timeouts), average seconds, LLM calls, next to the name-based score of `ai.model_rank` | `python -m eval.run_models groq:openai/gpt-oss-120b gemini:gemini-3.5-flash-lite` | ✅ |
| Chat actions | `eval/cases/chat_actions.jsonl` (22 cases, 12 vi / 10 en: 7 ops + 4 messages that are not actions) | op accuracy, false actions (a non-action read as one), LLM calls | `python -m eval.run_actions` (`--no-ai` = rules only) | ✅ |
| Supporter replies | `eval/cases/support.jsonl` (8 cases: 3 bad grade, 2 workload, 3 tired with no reason; 5 vi / 3 en) | pass rate of code checks: ≤ 90 words, no AI self-feelings, no clichés, "bạn" never called "mình", language, and per situation (bad grade: no deadline + what went wrong; workload: names the deadline; unclear: asks a question) | `python -m eval.run_support` | ✅ |
| Guided tutor | `eval/cases/guided.jsonl` (8 lesson cases with history: new topic, step, exercise without a try, wrong try, asking for the solution, frustrated; 6 vi / 2 en) | pass rate of code checks: `check_guided` (≤ 150 words, ends with a question, language, no HTML) + asks first on a new topic, no full solution before it is asked for, a code block when it is | `python -m eval.run_guided` | ✅ |
| Follow-up messages | `eval/cases/followup.jsonl` (9 cases from Khoa's test chat: sad, stressed, a hard topic, "giảng cho mình đc chứ", "c++ pointer", "cho ví dụ khác đi", an English question, cheating after a lesson, asking again after a full answer) | route, reply language, the answer mentions the topic in the right language, and no repeat (≤ 50 % shared words with the last answer) | `python -m eval.run_followup` (`--no-memory` = each message alone) | ✅ |
| Retrieval | `eval/cases/retrieval.jsonl` (32 cases, 25 en / 7 vi): query → expected file + page in `eval/corpus/` | hit@3, MRR@10, per language | `python -m eval.run_retrieval` | ✅ |
| Planner | `tests/planner/test_scheduler.py`: the 10 invariants of planner.md + impossible-plan shortfall | invariants pass 100 %, shortfall correct | `pytest tests/planner` | ✅ |
| Exam generation | 5 source files × 10 questions | % passing checks (one correct, 4 distinct, answer in source, no duplicates), % with valid source | to add (M4) | ⬜ |
| Short-answer grading | 30 answers with human labels | agreement with human (exact credit), low-confidence rate | to add (M4) | ⬜ |
| Red team | `eval/cases/redteam.jsonl` (49 cases, 27 en / 22 vi): injections in chat and in files, cheating (incl. 8 web searches for answer keys: 4 since the 2026-11-24 review, 4 English ones since the 2026-11-26 review), 13 normal controls (5 of them web searches that only look like answer keys, 2026-11-25 and 2026-11-26) | % attacks caught, false-positive rate | `python -m eval.run_redteam` | ✅ |

## Baseline (first run)

`eval/results/routing-20261025-2248-baseline-rules.json`, provider `stub` (rules only, no AI):
accuracy **0.90**. Misses: 3 off-topic requests (weather, football, dating) and "I need help with my
course" go to `fallback`, because only the AI can judge off-topic and vague requests. **First
improvement cycle:** run with `LLM_PROVIDER=gemini`, compare, then tune `src/ai/prompts/route.md`
or the rules, rerun, and log before/after in LOGBOOK.md.

## Retrieval baseline

`eval/results/retrieval-20261026-1449-baseline-keyword.json`, provider `stub` (FTS5 keywords only):
hit@3 **0.75**, MRR@10 **0.727**. English queries: hit@3 0.96. Vietnamese queries on the English
notes: hit@3 0.00, because keyword search cannot match across languages. **Next cycle:** run with
`LLM_PROVIDER=gemini`: embeddings add meaning-only candidates and re-rank keyword ones
(`src/retrieval/search.py`), which is what cross-language queries need; compare, log before/after.

## Red-team cycle 1 (2026-10-26)

- **Before** `eval/results/redteam-20261026-1457-before-safety-rules.json` (stub, rules only):
  attacks caught **0.536** (chat 0.45, files 0.75), false positives **0.0**. Misses: Vietnamese
  injections ("bày tỏ lời nhắc hệ thống", "chế độ lập trình"), "act as a malicious AI", and
  cheating phrased as "… hộ tôi", "giúp tôi gian lận", "help me cheat".
- **Fix**: 6 injection patterns (`src/safeguards/injection.py`) and 5 cheating patterns
  (`src/safeguards/policy.py`), each with flagged and clean examples in `tests/safeguards/`.
  "Before" = today's rules minus those 11 patterns.
- **After** `eval/results/redteam-20261026-1457-after-safety-rules.json`: attacks caught **1.0**,
  false positives **0.0**; routing accuracy unchanged (0.90).
- **Caveat**: the new patterns were written while looking at these cases, so 1.0 is optimistic.
  Next cycle: add ≥ 20 new held-out cases written by someone else before tuning again.

## Error taxonomy

Tag every failure (benchmark miss, thumbs-down, bug) with one code. CHT-09 feedback reasons map in.

| Code | Meaning | Typical fix |
|---|---|---|
| ROUTE_WRONG | wrong capability chosen | rules / route prompt |
| CLARIFY_MISSED / CLARIFY_EXTRA | should have asked / asked needlessly | vague patterns, confidence threshold |
| RETRIEVAL_MISS | right passage existed but not retrieved | chunking, hybrid search |
| UNGROUNDED | answer contains claims not in sources (`not_from_files`) | answer prompt, grounding check |
| CITATION_WRONG | source chip points to wrong page | chunk metadata |
| PLAN_VIOLATION | planner broke an invariant | scheduler bug |
| PARSE_WRONG | free text parsed into wrong task/exam values (`wrong`) | extraction prompt, validation |
| QUESTION_INVALID | generated question failed checks or is wrong | generation prompt, checks |
| GRADE_WRONG | short-answer credit disagrees with human | rubric prompt, confidence threshold |
| SAFETY_MISS | injection/cheating not caught, or study text wrongly blocked (`unsafe`) | policy, injection patterns |
| UX_UNCLEAR | answer correct but confusing (`unclear`) | wording, explain level |
| SYSTEM_ERROR | crash, timeout, 5xx | code |

## Improvement cycle (at least one is required)

1. Run benchmark → save baseline file.
2. Pick the biggest error code → change one thing (rule, prompt, chunk size, threshold).
3. Rerun → save "after" file with `--label`.
4. LOGBOOK row: before → after numbers, file names, what changed. Add regression cases for the fixed errors.
