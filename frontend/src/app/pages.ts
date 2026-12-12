/** The app's pages, as the nav rail lists them (prototype order). */
export const NAV = ['courses', 'schedule', 'lecture', 'exams', 'progress', 'account'] as const

export type PageKey = (typeof NAV)[number] | 'dashboard' | 'book' | 'chat'

/** Which page a path belongs to (nav highlight, Butler context pill). */
export function pageName(pathname: string): PageKey {
  const first = pathname.split('/')[1] ?? ''
  if (first === 'books') return 'book'
  if ((NAV as readonly string[]).includes(first) || first === 'chat') return first as PageKey
  return 'dashboard'
}

/** What the butler is told about where the student is: `book:<id>` inside a Book (A20). */
export function butlerPage(pathname: string): string {
  const m = /^\/books\/(\d+)/.exec(pathname)
  return m ? `book:${m[1]}` : pageName(pathname)
}
