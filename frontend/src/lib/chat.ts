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

// CHT-01: the model writes math as \( … \) and \[ … \]; remark-math reads $$ … $$, inline when
// it sits inside a line. Single $ is not math, so "$5" stays text. Code is never changed.
const CODE_OR_MATH = /(```[\s\S]*?```|`[^`\n]*`)|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)/g

/** Turn \( x \) into inline math and \[ x \] into a math block, outside code (CHT-01). */
export function mathToDollars(text: string): string {
  return text.replace(CODE_OR_MATH, (all, code?: string, block?: string, inline?: string) => {
    if (code !== undefined) return all
    if (block !== undefined) return `\n$$\n${block.trim()}\n$$\n`
    return `$$${(inline ?? '').trim()}$$`
  })
}

/** The site name shown on a web source chip: "en.wikipedia.org" (IDEA-001 Phase 5). */
export function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
