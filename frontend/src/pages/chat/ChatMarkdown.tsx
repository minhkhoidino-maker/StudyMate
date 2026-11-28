import { Check, Copy } from 'lucide-react'
import { memo, useState, type ComponentProps, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import 'katex/dist/katex.min.css'
import Markdown, { type Components, type Options } from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'

import { cleanAnswer, linkCitations, mathToDollars, type SourceRef } from '../../lib/chat'
import { TermMark, useTermFor } from './parts/terms'

// CHT-01: formulas as KaTeX ("k × m", "2⁸"); only $$ … $$ is math (see mathToDollars)
const remarkPlugins: Options['remarkPlugins'] = [
  remarkGfm,
  [remarkMath, { singleDollarTextMath: false }],
]
const rehypePlugins: Options['rehypePlugins'] = [
  [rehypeKatex, { throwOnError: false, strict: false }],
]

function CodeBlock({ children, code }: { children: ReactNode; code: string }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  return (
    <div className="group/code relative my-3">
      <pre className="overflow-x-auto rounded-md bg-surface-2 p-3.5 pr-12 text-[13px] leading-relaxed">
        {children}
      </pre>
      <button
        type="button"
        aria-label={copied ? t('chat.copied') : t('chat.copyCode')}
        onClick={() => {
          void navigator.clipboard?.writeText(code).then(() => {
            setCopied(true)
            window.setTimeout(() => setCopied(false), 1500)
          })
        }}
        className="pressable absolute top-2 right-2 grid size-7 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-ink"
      >
        {copied ? (
          <Check size={14} strokeWidth={1.5} aria-hidden />
        ) : (
          <Copy size={14} strokeWidth={1.5} aria-hidden />
        )}
      </button>
    </div>
  )
}

/** KaTeX output: never machine-translated; a block formula wider than the bubble scrolls, so it
 * takes keyboard focus to be scrolled with the arrow keys (CHT-01). */
function BlockFormula(props: ComponentProps<'span'>) {
  const { t } = useTranslation()
  return <span {...props} translate="no" tabIndex={0} role="group" aria-label={t('chat.formula')} />
}

function mathSpan(props: ComponentProps<'span'>) {
  const classes = props.className?.split(' ') ?? []
  if (classes.includes('katex-display')) return <BlockFormula {...props} />
  if (classes.includes('katex')) return <span {...props} translate="no" />
  return <span {...props} />
}

function textOf(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(textOf).join('')
  if (node && typeof node === 'object' && 'props' in node) {
    return textOf((node as { props: { children?: ReactNode } }).props.children)
  }
  return ''
}

/** **bold**: a new term of this teaching turn gets its mark and definition (CHT-17). */
function Strong({ children }: { children?: ReactNode }) {
  const term = useTermFor(textOf(children), 'new')
  if (term) return <TermMark term={term}>{children}</TermMark>
  return <strong className="font-semibold text-ink">{children}</strong>
}

/** *italic*: a term learned earlier gets the recall mark (CHT-17). */
function Emphasis({ children }: { children?: ReactNode }) {
  const term = useTermFor(textOf(children), 'recall')
  if (term) return <TermMark term={term}>{children}</TermMark>
  return <em>{children}</em>
}

const components: Components = {
  p: ({ children }) => <p className="my-2 first:mt-0 last:mb-0">{children}</p>,
  strong: ({ children }) => <Strong>{children}</Strong>,
  em: ({ children }) => <Emphasis>{children}</Emphasis>,
  ul: ({ children }) => (
    <ul className="my-2 list-disc space-y-1 pl-5 marker:text-muted">{children}</ul>
  ),
  ol: ({ children }) => (
    <ol className="my-2 list-decimal space-y-1 pl-5 marker:text-muted">{children}</ol>
  ),
  li: ({ children }) => <li className="pl-1">{children}</li>,
  h1: ({ children }) => <h3 className="mt-4 mb-2 text-lg font-semibold">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-4 mb-2 text-lg font-semibold">{children}</h3>,
  h3: ({ children }) => <h4 className="mt-3 mb-1.5 font-semibold">{children}</h4>,
  h4: ({ children }) => <h4 className="mt-3 mb-1.5 font-semibold">{children}</h4>,
  a: ({ href, title, children }) =>
    href?.startsWith('/library?') ? (
      <Citation href={href} file={title ?? ''}>
        {children}
      </Citation>
    ) : (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="text-accent underline underline-offset-2"
      >
        {children}
      </a>
    ),
  blockquote: ({ children }) => (
    <blockquote className="my-2 rounded-md bg-surface-2 px-3.5 py-2 text-muted">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="my-4 border-line" />,
  pre: ({ children }) => (
    <CodeBlock code={textOf(children).replace(/\n$/, '')}>{children}</CodeBlock>
  ),
  code: ({ className, children }) =>
    className ? (
      <code className={`font-mono ${className}`}>{children}</code>
    ) : (
      <code className="rounded bg-surface-2 px-1.5 py-0.5 font-mono text-[0.9em]">{children}</code>
    ),
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto">
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border-b border-line px-3 py-2 text-left align-bottom font-semibold">
      {children}
    </th>
  ),
  td: ({ children }) => <td className="border-b border-line px-3 py-2 align-top">{children}</td>,
  span: ({ node: _node, ...props }) => mathSpan(props),
}

/** A citation in the text, "[file, p. N]" from the model, as a small page link (CHT-01). */
function Citation({ href, file, children }: { href: string; file: string; children: ReactNode }) {
  const { t } = useTranslation()
  return (
    <Link
      to={href}
      title={file}
      aria-label={t('chat.citation', { file, page: textOf(children) })}
      className="pressable mx-0.5 inline-block rounded-full bg-surface-2 px-1.5 align-baseline text-xs leading-5 text-muted tabular-nums no-underline hover:bg-surface-3 hover:text-ink"
    >
      {children}
    </Link>
  )
}

/** An assistant answer as Markdown: lists, tables, code with a copy button, math. Raw HTML is
 * never rendered, so text from files or the model cannot inject markup (CHT-01, R7); KaTeX
 * builds its own markup from the formula and runs with `trust` off. */
export const ChatMarkdown = memo(function ChatMarkdown({
  text,
  sources = [],
}: {
  text: string
  sources?: SourceRef[]
}) {
  const { t } = useTranslation()
  const pageLabel = t('chat.page', { page: '{{page}}' })
  return (
    <div className="chat-markdown leading-relaxed break-words">
      <Markdown
        remarkPlugins={remarkPlugins}
        rehypePlugins={rehypePlugins}
        components={components}
        skipHtml
      >
        {mathToDollars(linkCitations(cleanAnswer(text), sources, pageLabel))}
      </Markdown>
    </div>
  )
})
