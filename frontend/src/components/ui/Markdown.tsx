import type { ReactNode } from 'react'

import { parseBlocks, type Block } from '../../lib/markdown'

/**
 * A small, safe Markdown renderer for chat answers (CHT-01): paragraphs and line breaks, headings,
 * bullet and numbered lists, quotes, code blocks, **bold**, *italic*, `code` and http(s) links.
 * It only builds React elements (no HTML strings), so text from the AI or from a file can never
 * add markup or scripts. Anything it does not know stays plain text.
 */
export function Markdown({ text, className = '' }: { text: string; className?: string }) {
  return (
    <div className={`flex flex-col gap-2 break-words ${className}`}>
      {parseBlocks(text).map((block, i) => renderBlock(block, i))}
    </div>
  )
}

function renderBlock(block: Block, key: number): ReactNode {
  switch (block.kind) {
    case 'heading':
      return (
        <p key={key} className="font-semibold">
          {inline(block.text)}
        </p>
      )
    case 'ul':
    case 'ol': {
      const List = block.kind
      return (
        <List
          key={key}
          className={`flex flex-col gap-1 pl-5 ${block.kind === 'ul' ? 'list-disc' : 'list-decimal'}`}
        >
          {block.items.map((item, i) => (
            <li key={i}>{inline(item)}</li>
          ))}
        </List>
      )
    }
    case 'quote':
      return (
        <blockquote key={key} className="border-l-2 border-line pl-3">
          {withBreaks(block.lines)}
        </blockquote>
      )
    case 'code':
      return (
        <pre key={key} className="overflow-x-auto rounded-md bg-surface-3 p-3 text-sm">
          <code>{block.text}</code>
        </pre>
      )
    default:
      return <p key={key}>{withBreaks(block.lines)}</p>
  }
}

function withBreaks(lines: string[]): ReactNode[] {
  return lines.flatMap((line, i) =>
    i === 0 ? inline(line) : [<br key={`br${i}`} />, ...inline(line)],
  )
}

// `code` · **bold** · *italic* (a star followed by a non-space) · [text](https://…)
const INLINE =
  /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\*[^*\s][^*\n]*\*)|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g

function inline(text: string): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  for (const m of text.matchAll(INLINE)) {
    const at = m.index ?? 0
    if (at > last) out.push(text.slice(last, at))
    const token = m[0]
    if (m[1]) {
      out.push(
        <code key={at} className="rounded bg-surface-3 px-1 py-0.5 text-[0.9em]">
          {token.slice(1, -1)}
        </code>,
      )
    } else if (m[2]) {
      out.push(
        <strong key={at} className="font-semibold">
          {inline(token.slice(2, -2))}
        </strong>,
      )
    } else if (m[3]) {
      out.push(<em key={at}>{token.slice(1, -1)}</em>)
    } else {
      out.push(
        <a
          key={at}
          href={m[5]}
          target="_blank"
          rel="noopener noreferrer"
          className="text-accent underline"
        >
          {m[4]}
        </a>,
      )
    }
    last = at + token.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}
