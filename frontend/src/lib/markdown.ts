/** Block parser for the chat Markdown renderer (components/ui/Markdown.tsx, CHT-01). */

export type Block =
  | { kind: 'p'; lines: string[] }
  | { kind: 'heading'; text: string }
  | { kind: 'ul' | 'ol'; items: string[] }
  | { kind: 'quote'; lines: string[] }
  | { kind: 'code'; text: string }

const FENCE = /^\s*```/
const HEADING = /^\s*#{1,6}\s+(.*)$/
const BULLET = /^\s*[-*•]\s+(.*)$/
const NUMBERED = /^\s*\d{1,3}[.)]\s+(.*)$/
const QUOTE = /^\s*>\s?(.*)$/

/** Quoted passages and list items often start with a file's own heading ("# Recursion"). */
const dropHeadingMark = (line: string) => line.replace(/^#{1,6}\s+/, '')

/** Split text into blocks. Exported for tests. */
export function parseBlocks(text: string): Block[] {
  const lines = text.replace(/\r\n?/g, '\n').split('\n')
  const blocks: Block[] = []
  let i = 0
  const collect = (re: RegExp) => {
    const out: string[] = []
    let m: RegExpExecArray | null
    while (i < lines.length && (m = re.exec(lines[i]))) {
      out.push(m[1])
      i++
    }
    return out
  }
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) {
      i++
    } else if (FENCE.test(line)) {
      const body: string[] = []
      i++
      while (i < lines.length && !FENCE.test(lines[i])) body.push(lines[i++])
      i++ // the closing fence, if any
      blocks.push({ kind: 'code', text: body.join('\n') })
    } else if (HEADING.test(line)) {
      blocks.push({ kind: 'heading', text: HEADING.exec(line)![1] })
      i++
    } else if (BULLET.test(line)) {
      blocks.push({ kind: 'ul', items: collect(BULLET).map(dropHeadingMark) })
    } else if (NUMBERED.test(line)) {
      blocks.push({ kind: 'ol', items: collect(NUMBERED).map(dropHeadingMark) })
    } else if (QUOTE.test(line)) {
      blocks.push({ kind: 'quote', lines: collect(QUOTE).map(dropHeadingMark) })
    } else {
      const para: string[] = []
      while (
        i < lines.length &&
        lines[i].trim() &&
        ![FENCE, HEADING, BULLET, NUMBERED, QUOTE].some((re) => re.test(lines[i]))
      ) {
        para.push(lines[i++])
      }
      blocks.push({ kind: 'p', lines: para })
    }
  }
  return blocks
}
