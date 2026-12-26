# 0010. The chat uses the student's files only when asked

Date: 2026-11-22 · Status: proposed (Khoa, chat owner) · Decider: lead

## Context
Every `explain` and `retrieval` question searched the student's whole library when no file was
attached, and any passage scoring at least `RETRIEVAL_MIN_SCORE` (0.25) became the source of the
answer. In the team test (meeting 2026-11-21) students asked a general question, did not choose a
file, and got an answer built on a loosely related file with its source chips. They found this
surprising, and the extra chips made the chat hard to read.

## Decision
- **The library is searched only when the student asks for it**: a file is attached, or the
  message names their own material (the retrieval rule words: "trong slide / tài liệu / chương",
  "my notes / lecture / files"), or it is a short follow-up of such a message.
- **Otherwise the answer is general, with no source chips and no "not from your files" label.**
  If the student has at least one ready file, a last quick reply offers the search:
  "Tìm <topic> trong tài liệu của mình" / "Find <topic> in my files". Its text matches the
  retrieval rule, so pressing it routes to retrieval with no AI call for routing.
- The label stays for a file search that found nothing above the minimum score (engineering rule 4.7).

## Options considered
- **Raise the minimum score** (0.25 → about 0.45) and keep searching every question: a guessed
  number that drifts with each student's files; it would still pick files the student did not ask for.
- **A "use my files" toggle in the composer**: clear, but it needs a schema field and one more
  control in an already full composer.

## Consequences
- Fewer chips and no surprise sources; one extra tap for a student who wanted their files but did
  not say so.
- Changes the CHT-01 behaviour written by the lead, so the lead decides.
- No schema change, no new dependency. Tests: `tests/orchestrator/test_routing.py`.

## Update 2026-11-24 (Khôi, review of PRs #16–#25)
- More ways to name one's own material now count as asking for files: "slide / file / tài liệu
  của mình", "slide tuần 3", "chương 2", "chapter 3", "the pdf I uploaded", "the lecture".
  Before this ADR they searched the library anyway; without them they lost their sources.
  "chương trình" (a program) does not count as "chương" (a chapter).
- The "Find … in my files" button also appears when only the shared library has files, the
  same scope that `retrieval.search` uses. (No longer true since 2026-11-26: the shared library
  is dropped, [ADR 0015](0015-drop-shared-library.md); the button follows the student's own files.)
- Routing benchmark (rules only, `LLM_PROVIDER=stub`): 0.862 on 58 cases before, 0.871 on 62
  after (the 4 new cases pass; the same 8 LLM-only cases miss).

## Update 2026-11-25: a message sent with a file is answered from it (CHT-07)

Found on the local app: the student uploaded "Chuong 3_Phuong phap dem.pdf" (ready, 37 pages)
and sent "dạy mình phần 1" with it. The LLM router only sees the text, saw no topic and chose
`clarify`, whose fixed text ("Bạn muốn làm gì?") never opens the file.

- `route_request(..., attached=True)`: a `clarify` decision becomes `explain` with the reason
  "message sent with a file". Decline, planner, quiz, exam and web decisions are not changed.
- When the search finds no passage above `RETRIEVAL_MIN_SCORE` in the attached files ("phần 1"
  matches nothing), the teacher gets the files' first passages in page order instead of
  answering with no source.
- The routing benchmark is not affected: its cases have no attached files.
