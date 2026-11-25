# 0013. Math formulas in chat answers: remark-math + rehype-katex

Date: 2026-11-25 · Status: proposed (Khoa, chat owner) · Decider: lead

## Context
Khoa's test on the local app (Chương 3, Phương pháp đếm): the models write formulas as LaTeX,
`\(k \times m\)`, `\(2^8 = 256\)`. `react-markdown` has no math support and Markdown treats `\(`
as an escaped `(`, so the student saw "(k \times m)". Counting, probability and algorithm
analysis answers are full of formulas, so plain text is hard to read.

## Decision
- **New frontend dependencies:** `remark-math` 6.0.0 (finds math in Markdown), `rehype-katex`
  7.0.1 (draws it with KaTeX) and `katex` 0.19.1. `katex` is pinned through `overrides`:
  `rehype-katex` asks for 0.16, which `npm audit` flags (GHSA-238p-pmpm-9mq7); 0.19.1 is patched.
  About 270 kB of CSS and fonts, loaded with the chat page only.
- **Only `$$ … $$` is math** (`singleDollarTextMath: false`), so "$5" stays text.
  `lib/chat.mathToDollars` turns the models' `\( … \)` into inline `$$ … $$` and `\[ … \]` into a
  block, and never touches code.
- **Safety:** raw HTML is still skipped (`skipHtml`). KaTeX builds its own markup from the formula
  with `trust` off, and a broken formula is shown as text (`throwOnError: false`), never an error.
- A long formula scrolls sideways inside the answer (`.chat-markdown .katex-display`), so the
  page never scrolls sideways at 360 px.

## Alternatives
- Tell the model not to write LaTeX and replace `\times` with ×: no new package, but fractions
  and C(n, r) stay hard to read, and free models do not always follow the rule.
- MathJax: bigger and slower than KaTeX for the same use.

## Consequences
Formulas are readable in both themes and on phones (checked on the local app at 375 px, light,
and at desktop width, dark). Exam pages and other Markdown views are not changed.
