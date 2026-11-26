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

/** The part of a file Source a chip or citation needs (CHT-01). */
export type SourceRef = { file_id: number; file_name: string; page: number; snippet?: string }

/** One chip per file under an answer, with its cited pages in order (CHT-01). */
export type SourceGroup = { fileId: number; fileName: string; pages: SourceRef[] }

/** Group sources by file in the order they first appear; pages sorted, each page once. */
export function groupSources(sources: SourceRef[]): SourceGroup[] {
  const groups = new Map<number, SourceGroup>()
  for (const source of sources) {
    const group = groups.get(source.file_id) ?? {
      fileId: source.file_id,
      fileName: source.file_name,
      pages: [],
    }
    if (!group.pages.some((p) => p.page === source.page)) group.pages.push(source)
    groups.set(source.file_id, group)
  }
  for (const group of groups.values()) group.pages.sort((a, b) => a.page - b.page)
  return [...groups.values()]
}

/** Where a page of a file opens in the Library, with the passage highlighted (CHT-03). */
export function sourceHref(source: SourceRef): string {
  const hl = encodeURIComponent((source.snippet ?? '').slice(0, 160))
  return `/library?file=${source.file_id}&page=${source.page}&hl=${hl}`
}

// "[IP-10.pdf, p. 3]", "[file=IP-10.pdf, p. 3]", "[a.pdf, tr. 3; b.pdf, p. 9]"; not "[x](url)"
const BRACKET = /(```[\s\S]*?```|`[^`\n]*`)|\[([^[\]\n]{1,300})\](?!\()/g
const ONE_CITATION = /^\s*(?:file\s*=\s*)?["']?(.+?)["']?\s*,\s*(?:p|tr|page|trang)\.?\s*(\d+)\s*$/i

/**
 * Turn the model's citations "[file, p. N]" into small links to that page (CHT-01): Markdown
 * links `[tr. N](/library?… "file name")`, drawn as page pills by ChatMarkdown. A citation of a
 * file or page that is not among the answer's sources keeps its text, without "file=".
 */
export function linkCitations(text: string, sources: SourceRef[], pageLabel: string): string {
  return text.replace(BRACKET, (all, code?: string, inside?: string) => {
    if (code !== undefined || inside === undefined) return all
    const parts = inside.split(';').map((part) => ONE_CITATION.exec(part))
    if (parts.some((m) => m === null)) return all
    const pieces = (parts as RegExpExecArray[]).map(([, name, page]) => {
      const wanted = name.trim().toLowerCase()
      const hit = sources.find(
        (s) => s.page === Number(page) && s.file_name.trim().toLowerCase() === wanted,
      )
      if (!hit) return null
      const title = hit.file_name.replace(/["\\]/g, '')
      return `[${pageLabel.replace('{{page}}', page)}](${sourceHref(hit)} "${title}")`
    })
    if (pieces.some((p) => p === null)) return all.replace(/\[\s*file\s*=\s*/i, '[')
    return pieces.join(' ')
  })
}
