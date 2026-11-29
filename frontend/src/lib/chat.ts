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

/** encodeURIComponent leaves ( ) ' ! * as they are; a ")" from a passage of code ended the
 *  Markdown link early and the rest of the URL showed as text (2026-11-29). */
function encodeForLink(text: string): string {
  return encodeURIComponent(text).replace(
    /[()'!*]/g,
    (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`,
  )
}

/** Where a page of a file opens in the Library, with the passage highlighted (CHT-03). */
export function sourceHref(source: SourceRef): string {
  const hl = encodeForLink((source.snippet ?? '').slice(0, 160))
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

/** A response whose sources are worth showing: it used passages of the student's files. Level
 *  checks, diagnostic questions, file choices and clarifying questions only ask something, so
 *  they carry no source chips (CHT-01, CHT-17). */
export function showsSources(
  response:
    | {
        route: string
        sources: unknown[]
        parts?: readonly { kind: string; purpose?: string }[] | null
      }
    | undefined,
): boolean {
  if (!response || response.sources.length === 0 || response.route === 'clarify') return false
  const asks = ['diagnostic', 'self_rating', 'pick_part', 'pick_file', 'learn_intent']
  return !(response.parts ?? []).some((p) => p.kind === 'choices' && asks.includes(p.purpose ?? ''))
}

const QUOTE_CHARS = 300
/** How much of the side answer "Bring to main chat" puts into the main composer (CHT-19). */
export const BRING_CHARS = 400

/** Plain words for a quote: code blocks become "[code]", Markdown marks and LaTeX $ go. */
function flatten(text: string): string {
  return text
    .replace(/```[\s\S]*?(```|$)/g, ' [code] ')
    .replace(/`([^`]*)`/g, '$1')
    .replace(/(\*\*|__|~~)(.+?)\1/g, '$2')
    .replace(/^\s{0,3}(#{1,6}|>|[-*+]|\d+\.)\s+/gm, '')
    .replace(/\$+/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

/** An answer as a Markdown quote for the side composer, cut to a few sentences (CHT-19). */
export function quoteOf(text: string): string {
  const flat = flatten(text)
  const cut = flat.length > QUOTE_CHARS ? `${flat.slice(0, QUOTE_CHARS).trimEnd()}…` : flat
  return `> ${cut}\n\n`
}

/** The text "Bring to main chat" drafts: the last side answer, trimmed (CHT-19). */
export function bringText(prefix: string, answer: string): string {
  const flat = flatten(answer)
  const cut = flat.length > BRING_CHARS ? `${flat.slice(0, BRING_CHARS).trimEnd()}…` : flat
  return `${prefix}${cut}`
}
