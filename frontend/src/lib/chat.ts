/**
 * Some models put `<br>` inside table cells. Raw HTML is never rendered (R7), so turn it into
 * text: a separator inside a table row, a line break elsewhere (CHT-01).
 */
export function cleanAnswer(text: string): string {
  return text
    .split('\n')
    .map((line) =>
      line.trimStart().startsWith('|')
        ? line.replace(/<br\s*\/?>/gi, '; ')
        : line.replace(/<br\s*\/?>/gi, '  \n'),
    )
    .join('\n')
}

// CHT-01: the models write math as \( … \), \[ … \] or, like Gemini, $ … $; remark-math reads
// $$ … $$, inline inside a line and a block when it stands on its own lines. A single $ pair is
// math only the pandoc way (no space just inside the dollars, no digit right after the closing
// one), so "$5", "$5 and $10" and "$5-$10" stay text. Code is never changed.
const CODE_OR_MATH = new RegExp(
  [
    /(```[\s\S]*?```|`[^`\n]*`)/.source, // 1: code
    /\\\[([\s\S]+?)\\\]/.source, // 2: \[ … \]
    /\\\(([\s\S]+?)\\\)/.source, // 3: \( … \)
    /(?<=^|\n)[ \t]*\$\$([^\n$]+?)\$\$[ \t]*(?=\n|$)/.source, // 4: $$ … $$ alone on a line
    /(?<![\\$\w])\$(?=[^\s$])([^$\n]*?[^\s$\\])\$(?![\d\w$])/.source, // 5: $ … $
  ].join('|'),
  'g',
)

/** Turn \( x \) and $ x $ into inline math, \[ x \] and a $$ x $$ line into a math block,
 * outside code (CHT-01). */
export function mathToDollars(text: string): string {
  return text.replace(
    CODE_OR_MATH,
    (all, code?: string, block?: string, inline?: string, line?: string, single?: string) => {
      if (code !== undefined) return all
      const display = block ?? line
      if (display !== undefined) return `\n$$\n${display.trim()}\n$$\n`
      return `$$${(inline ?? single ?? '').trim()}$$`
    },
  )
}

/** The site name shown on a web source chip: "en.wikipedia.org" (IDEA-001 Phase 5). */
export function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
