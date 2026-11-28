# Antigravity Handoff Beacon (`lead/eval-antigravity-small-tasks`)

- **Started:** 2026-11-28 14:12 (+07:00)
- **Worktree:** `C:\Users\Skadi\Documents\GitHub\StudyMate\.claude\worktrees\antigravity`
- **Branch:** `lead/eval-antigravity-small-tasks` (from `lead/cht-14-prompt-followups` at `f83185b`)

---

## Task 1 — Windows Console UTF-8 Safety for `eval/run_*.py`

- **Status:** `DONE`
- **Commit:** `a2dd0b7` — `eval(R8): runners print safely on Windows consoles [Antigravity]`
- **Changes:**
  - Added `configure_console(stream=None)` in `eval/__init__.py` to reconfigure `sys.stdout` to `utf-8` with `errors="replace"`.
  - Wired `configure_console()` at the start of `main()` in all 10 `eval/run_*.py` scripts (`run_actions`, `run_cards`, `run_eval`, `run_followup`, `run_guided`, `run_models`, `run_quality`, `run_redteam`, `run_retrieval`, `run_support`).
  - Added `tests/test_eval_console.py` (2 tests covering `configure_console` and `eval.run_redteam.main()` on a `cp1252` `TextIOWrapper` with Vietnamese failure text).
- **Verification (`LLM_PROVIDER=stub`):** `ruff check .` passed; `pytest tests/test_eval_console.py tests/safeguards` passed (`146 passed`).

---

## Task 2 — Browser Check: Ask StudyMate Panel Keyboard (`lead/cht-17-a11y-keyboard`)

- **Status:** `DONE` (browser verification at `http://127.0.0.1:5221/dashboard` as Guest, backend `LLM_PROVIDER=stub` on `127.0.0.1:8071`; no code modified on `lead/cht-17-a11y-keyboard`, temporary worktree removed)
- **Configurations tested:**
  - Wide (`1280x800`) Light & Dark
  - Mobile (`360x780`) Light & Dark

### Checklist

1. **Open panel moves focus to composer (`role="dialog"`, `aria-modal="true"`):**
   - **PASS** across all 4 configurations when opening on the **Chat** tab: `document.activeElement` moved immediately to `<textarea placeholder="Ask about your courses, plan your week, or make a quiz">`.
   - **FAIL** when reopening on a remembered **Lesson** tab (observed in Wide Dark and Mobile Light): `document.activeElement` stayed outside the dialog on `<button aria-label="Ask StudyMate">Ask StudyMate</button>` (`inDialog: false`) until the user pressed `Tab`/`Shift+Tab`. (Root cause: `useDialogFocus` in `askPanelA11y.ts` queries `textarea:not([disabled])` which matches the `<textarea>` inside the `hidden` Chat tabpanel, so `.focus()` on a hidden element is a no-op instead of falling back to `tabbables(root)[0]`.)
2. **`ArrowRight` / `ArrowLeft` / `Home` / `End` on tablist (`#ask-tab-chat`, `#ask-tab-lesson`):**
   - **PASS** across all 4 configurations: focus moves between tabs, wraps on `ArrowRight`/`ArrowLeft`, jumps on `Home`/`End`, updates `aria-selected="true"`/`"false"`, updates roving `tabindex="0"`/`"-1"`, and switches the visible panel (`#ask-panel-chat` <-> `#ask-panel-lesson`).
3. **`Tab` / `Shift+Tab` focus trap (no escape outside `[role="dialog"]`):**
   - **PASS** across all 4 configurations on both **Chat** tab (14 `Tab` + 10 `Shift+Tab`, 0 escapes) and **Lesson** tab (8–12 `Tab` + 6–10 `Shift+Tab`, 0 escapes; cycles between `#ask-tab-lesson` and `"Close"` button).
4. **`Escape` closes panel and restores focus to opener:**
   - **PASS** across all 4 configurations: dialog closes and `document.activeElement` returns to `<button aria-label="Ask StudyMate">Ask StudyMate</button>`.
