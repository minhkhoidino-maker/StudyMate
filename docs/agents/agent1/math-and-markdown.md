# Math in chat: why answers came back as code, and the fix (lead's Q17)

The lead's first real test: a math problem got **code blocks** instead of math. I traced it
through the prompts, the checks and the frontend renderer (main `9e5fca1`). Nothing is changed
yet; this is the plan for the prompt PRs (after Agent 3's handler fixes).

## 1. What the frontend does today (ADR 0013)

- `ChatMarkdown.tsx` renders Markdown with `remark-math` + `rehype-katex`; only `$$ … $$` is math.
- `lib/chat.ts` `mathToDollars` (lines 22–43) turns `\( … \)`, `\[ … \]`, `$ … $` (pandoc rule) and a
  `$$ … $$` line into KaTeX input, and **never touches code**: the first alternative of its regex
  is "code" (`` ``` … ``` `` or `` `…` ``) and is returned unchanged (line 37).
- So a formula the model puts in a code block or in backticks is shown as monospace raw text
  (`x^2 + 2x + 1 = 0`, `\frac{1}{2}`) in a grey code box with a copy button (`CodeBlock`,
  ChatMarkdown.tsx:22, :109). That is what the lead saw.

The renderer is right to leave code alone. The problem is upstream: the model was **told** to use
code, and the checks **reward** code blocks.

## 2. Causes found

| # | Where | What it says / does | Effect |
|---|---|---|---|
| 1 | `src/ai/prompts/guided_tutor.md:32` | "no LaTeX (write `n`, not `$n$`)" | the guided tutor writes math in backticks, by instruction. Out of date since ADR 0013 |
| 2 | `src/ai/prompts/web_answer.md:14–15` | "Never use LaTeX … Write math as plain text or inline code, e.g. `T(n) = 3T(n/2) + n^2`" | web answers put formulas in inline code, by instruction. Also out of date |
| 3 | `src/ai/prompts/chat_protocol.md:17` | "code in ``` blocks", nothing about math | no instruction where math goes, so models fall back to code fences (a common habit for "anything technical") |
| 4 | `src/safeguards/answer_quality.py:90` | rule `example` passes with **any** code block (`"```" in text`) | a beginner answer whose only "example" is a fenced calculation passes; the rewrite never fixes it |
| 5 | `answer_quality.py:67` | rule `structure` passes with any code block | same: a fenced formula counts as structure |
| 6 | `answer_quality.py:35–37` | `word_count` ignores everything inside code blocks | a long worked solution inside ``` escapes the length limit; a rewrite to proper prose + math would *grow* the count and may fail `length`, so the check pushes towards code |
| 7 | models' habit | many models fence math as ```` ```math ```` or ```` ```latex ```` | rendered as a code box, not math |

## 3. The fix

### 3.1 Prompts (cards and the existing prompts)

- One shared math rule in every card (`protocols/_rules.md`, framework section 10): formulas,
  equations and calculation steps as LaTeX between `$$ … $$` (inline inside a sentence, or a
  line of its own for display); ``` code blocks and backticks **only** for program code in a
  programming language; never a formula in a code block or in backticks.
- `guided_tutor.md:32`: replace "no LaTeX (write `n`, not `$n$`)" with the same rule (the lead
  approved, Q17). `web_answer.md:14–15`: same. `chat_protocol.md` section 1 "Format": add the
  rule. (Prompt PR, after Agent 3's handler fixes; each with eval before/after.)
- A worked math solution is written as numbered steps in prose, each step with its formula in
  `$$ … $$`, ending with the result in a display formula. Example the cards can show:

```markdown
1. Chuyển 3 sang vế phải: $$2x = 7 - 3$$
2. Rút gọn: $$2x = 4$$
3. Chia hai vế cho 2:

$$x = 2$$
```

### 3.2 Checks (`protocol_checks.py`, and `answer_quality.py` in the same PR)

`is_math_question(text)` **(new)**, pure code: math words ("phương trình", "giải", "tính",
"đạo hàm", "tích phân", "giới hạn", "xác suất", "ma trận", "chứng minh", "equation", "solve",
"derivative", "integral", "limit", "probability", "matrix", "prove") or a formula pattern (digits
or single letters joined by `= + − × ÷ ^ /`, `√`, `∫`, `Σ`), **and no programming signal**
(language names, "code", "hàm" + "trả về", "chương trình", "def", "return", `;`, `{`, file
extensions `.py/.js/...`, an attached code file).

New rule `math_not_code`, required when `is_math_question` is true:

- fails when any code block or inline code span holds math (a formula pattern) and no programming
  keyword (`def`, `return`, `print`, `for (`, `while`, `int `, `;`, `{`, `=>`, `import`);
- fails when the answer has a formula pattern outside `$$ … $$` / `\( \)` / `\[ \]` delimiters on
  a line that is otherwise only the formula (a bare formula line);
- the rewrite message says: "Write the math as LaTeX between $$ and $$, not in code blocks."

Adjust the old rules for math questions (only when `is_math_question`):

- `example`: a code block no longer counts as an example (answer_quality.py:90).
- `structure`: a code block no longer counts as structure (answer_quality.py:67); numbered steps do.
- `word_count`: count the words of a code block that is not program code (by the same keyword
  test), so prose + math is not penalised against fenced text (answer_quality.py:35–37).

Tests: math questions answered in fences fail `math_not_code`; the same answer in `$$` passes;
a Python question with a code block still passes (no regression for programming).

### 3.3 Frontend safety net (small, for Agent 2 / M5)

In `mathToDollars`, treat a fenced block whose language is `math`, `latex` or `tex` as a display
formula (`$$ … $$`) instead of code. Models often write them; other code blocks stay untouched.
Add cases to `lib/chat.test.ts`. This does not replace the prompt and check fix; it only rescues
the most common slip.

## 4. Markdown in general (what every card asks for)

- Short paragraphs, `-` lists, numbered steps, `|` tables; `**bold**` only for terms the card
  names (R10), `*italic*` only for recalled terms; no headings bigger than `###`, no HTML (the
  renderer skips HTML, ADR 0013), no emoji.
- Code blocks with a language tag (```` ```python ````), ≤ 12 lines in a tutoring turn unless the
  reveal rule allows the full solution (guided_solve).
- Citations `[file, p. N]` after the sentence (the renderer links them, `linkCitations`).
