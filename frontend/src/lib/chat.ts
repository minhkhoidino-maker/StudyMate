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

/** The site name shown on a web source chip: "en.wikipedia.org" (IDEA-001 Phase 5). */
export function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
