import katex from 'katex'
import 'katex/dist/katex.min.css'
import { useMemo } from 'react'

/** Render a LaTeX math expression using KaTeX. */
export function MathFormula({
  latex,
  displayMode = true,
  className = '',
}: {
  latex: string
  displayMode?: boolean
  className?: string
}) {
  const html = useMemo(() => {
    const cleaned = latex.trim().replace(/^\$\$?|\$\$?$/g, '')
    return katex.renderToString(cleaned, {
      displayMode,
      throwOnError: false,
      strict: false,
    })
  }, [latex, displayMode])

  return (
    <div
      className={`overflow-x-auto ${className}`}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  )
}
