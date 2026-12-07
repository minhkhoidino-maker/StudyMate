import { GlobalWorkerOptions, getDocument, type PDFDocumentProxy, type RenderTask } from 'pdfjs-dist'
import workerSrc from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { useEffect, useRef, useState } from 'react'

import { ErrorState, Loading } from '../../components/ui/States'

GlobalWorkerOptions.workerSrc = workerSrc

function PdfPageCanvas({
  doc,
  pageNumber,
  width,
  fallbackAspect,
  title,
  onMeasureAspect,
}: {
  doc: PDFDocumentProxy
  pageNumber: number
  width: number
  fallbackAspect: number
  title: string
  onMeasureAspect: (aspect: number) => void
}) {
  const hostRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [visible, setVisible] = useState(pageNumber <= 2)
  const [aspect, setAspect] = useState<number | null>(null)
  const [renderedWidth, setRenderedWidth] = useState(0)

  useEffect(() => {
    const el = hostRef.current
    if (!el || typeof IntersectionObserver === 'undefined') {
      return
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true)
        }
      },
      { rootMargin: '400px 0px' },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (!visible || !canvasRef.current || width <= 0) return
    let cancelled = false
    let renderTask: RenderTask | null = null

    doc
      .getPage(pageNumber)
      .then((pdfPage) => {
        if (cancelled || !canvasRef.current) return
        const baseViewport = pdfPage.getViewport({ scale: 1 })
        const pageAspect = baseViewport.height / baseViewport.width
        setAspect(pageAspect)
        if (pageNumber === 1) onMeasureAspect(pageAspect)

        const fitScale = width / baseViewport.width
        const dpr = window.devicePixelRatio || 1
        const viewport = pdfPage.getViewport({ scale: fitScale * dpr })
        const canvas = canvasRef.current
        const ctx = canvas.getContext('2d')
        if (!ctx) return

        canvas.width = Math.floor(viewport.width)
        canvas.height = Math.floor(viewport.height)
        canvas.style.width = `${Math.floor(baseViewport.width * fitScale)}px`
        canvas.style.height = `${Math.floor(baseViewport.height * fitScale)}px`

        renderTask = pdfPage.render({ canvas, canvasContext: ctx, viewport })
        return renderTask.promise
      })
      .then(() => {
        if (!cancelled) setRenderedWidth(width)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        if (err instanceof Error && err.name === 'RenderingCancelledException') return
      })

    return () => {
      cancelled = true
      renderTask?.cancel()
    }
  }, [doc, pageNumber, visible, width, onMeasureAspect])

  const height = width > 0 ? Math.floor(width * (aspect ?? fallbackAspect)) : undefined

  return (
    <div
      ref={hostRef}
      style={height ? { minHeight: `${height}px` } : undefined}
      className="relative flex w-full justify-center overflow-hidden rounded-sm bg-surface shadow-sm"
    >
      {visible && renderedWidth !== width && (
        <div className="absolute inset-0 grid place-items-center bg-surface-2/60">
          <Loading />
        </div>
      )}
      <canvas
        ref={canvasRef}
        role="img"
        aria-label={`${title} (${pageNumber})`}
        className="block max-w-full"
      />
    </div>
  )
}

/** Render all PDF pages in a scrollable canvas list so mouse-wheel scrolling works smoothly
 *  without a native browser PDF plugin layer getting stuck over other tabs (LIB-07). */
export function PdfPageViewer({
  url,
  page,
  title,
  onPageChange,
}: {
  url: string
  page: number
  title: string
  onPageChange?: (page: number) => void
}) {
  const containerRef = useRef<HTMLDivElement>(null)
  const pageRefs = useRef<(HTMLDivElement | null)[]>([])
  const lastProgrammaticPage = useRef<number>(page)
  const isSyncingFromScroll = useRef(false)
  const onPageChangeRef = useRef(onPageChange)

  const [loaded, setLoaded] = useState<{
    url: string
    reloadKey: number
    doc: PDFDocumentProxy
  } | null>(null)
  const [failed, setFailed] = useState<{ url: string; reloadKey: number } | null>(null)
  const [containerWidth, setContainerWidth] = useState(0)
  const [fallbackAspect, setFallbackAspect] = useState(1.414)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    onPageChangeRef.current = onPageChange
  }, [onPageChange])

  const doc = loaded?.url === url && loaded.reloadKey === reloadKey ? loaded.doc : null
  const hasError = failed?.url === url && failed.reloadKey === reloadKey

  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const update = () => {
      // Subtract horizontal padding (p-2 = 16px) so canvases fit without horizontal overflow.
      const next = Math.floor(el.clientWidth - 16)
      if (next > 0) setContainerWidth(next)
    }
    update()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(update)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    let cancelled = false
    const task = getDocument({ url, withCredentials: true })
    task.promise
      .then((nextDoc) => {
        if (!cancelled) setLoaded({ url, reloadKey, doc: nextDoc })
      })
      .catch(() => {
        if (!cancelled) setFailed({ url, reloadKey })
      })
    return () => {
      cancelled = true
      void task.destroy()
    }
  }, [url, reloadKey])

  // Scroll to the requested page when changed via buttons or citations.
  useEffect(() => {
    if (!doc) return
    if (isSyncingFromScroll.current) {
      isSyncingFromScroll.current = false
      lastProgrammaticPage.current = page
      return
    }
    const target = pageRefs.current[page - 1]
    if (target && lastProgrammaticPage.current !== page) {
      lastProgrammaticPage.current = page
      target.scrollIntoView({ behavior: 'smooth', block: 'start' })
    } else if (target && page > 1) {
      lastProgrammaticPage.current = page
      target.scrollIntoView({ block: 'start' })
    }
  }, [doc, page])

  // Update the active page number as the user scrolls with the mouse wheel.
  useEffect(() => {
    const root = containerRef.current
    if (!doc || !root || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(
      (entries) => {
        const visibleEntry = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0]
        if (!visibleEntry) return
        const idx = Number((visibleEntry.target as HTMLElement).dataset.page)
        if (!Number.isFinite(idx) || idx === lastProgrammaticPage.current) return
        lastProgrammaticPage.current = idx
        isSyncingFromScroll.current = true
        onPageChangeRef.current?.(idx)
      },
      { root, rootMargin: '-45% 0px -45% 0px', threshold: [0, 0.25, 0.5] },
    )
    for (const el of pageRefs.current) {
      if (el) observer.observe(el)
    }
    return () => observer.disconnect()
  }, [doc])

  if (hasError) {
    return <ErrorState onRetry={() => setReloadKey((k) => k + 1)} />
  }

  return (
    <div
      ref={containerRef}
      className="flex max-h-[70vh] w-full flex-col gap-3 overflow-y-auto rounded-md bg-surface-2 p-2"
    >
      {!doc ? (
        <Loading />
      ) : (
        Array.from({ length: doc.numPages }, (_, i) => {
          const pageNum = i + 1
          return (
            <div
              key={pageNum}
              data-page={pageNum}
              ref={(el) => {
                pageRefs.current[i] = el
              }}
            >
              <PdfPageCanvas
                doc={doc}
                pageNumber={pageNum}
                width={containerWidth}
                fallbackAspect={fallbackAspect}
                title={title}
                onMeasureAspect={setFallbackAspect}
              />
            </div>
          )
        })
      )}
    </div>
  )
}
