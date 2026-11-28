import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router'

import i18n from '../src/i18n'
import '../src/index.css'
import { ChatMarkdown } from '../src/pages/chat/ChatMarkdown'
import { LessonTree } from '../src/pages/chat/LessonTree'
import {
  LESSON,
  OFFER_PARTS,
  QUIZ_RESULT,
  SAFETY_PARTS,
  TEACHING_PARTS,
  TEACHING_TEXT,
} from '../src/pages/chat/parts/fixtures'
import { knownParts, MessageParts } from '../src/pages/chat/parts/MessageParts'

const params = new URLSearchParams(location.search)
document.documentElement.dataset.theme = params.get('theme') === 'dark' ? 'dark' : 'light'
void i18n.changeLanguage(params.get('lang') === 'en' ? 'en' : 'vi')

// No backend here: queries are off, and the library list is seeded so the term page chip links
const qc = new QueryClient({ defaultOptions: { queries: { enabled: false, retry: false } } })
qc.setQueryData(['files', {}], [{ id: 7, name: 'OOP_week4.pdf' }])

function Answer({ children }: { children: React.ReactNode }) {
  return (
    <article className="flex flex-col gap-2 rounded-sheet bg-surface p-4 md:p-6">{children}</article>
  )
}

function Sheet() {
  const text = <ChatMarkdown text={TEACHING_TEXT} />
  return (
    <main className="mx-auto grid max-w-6xl gap-6 p-4 md:grid-cols-[1fr_24rem] md:p-8">
      <div className="flex flex-col gap-6">
        <Answer>
          <MessageParts parts={knownParts(TEACHING_PARTS)} text={text} live onChoice={() => {}} />
        </Answer>
        <Answer>
          <MessageParts
            parts={knownParts(TEACHING_PARTS).filter((p) => p.kind === 'unit_quiz')}
            text={null}
            live={false}
            onChoice={() => {}}
            quizResults={{ [QUIZ_RESULT.quiz_id]: QUIZ_RESULT }}
          />
        </Answer>
        <Answer>
          <MessageParts parts={knownParts(OFFER_PARTS)} text={text} live onChoice={() => {}} />
        </Answer>
        <Answer>
          <MessageParts parts={knownParts(SAFETY_PARTS)} text={null} live onChoice={() => {}} />
        </Answer>
      </div>
      <aside className="flex max-h-[80vh] flex-col rounded-sheet bg-surface pt-4" aria-label="Lesson">
        <LessonTree lesson={LESSON} onJump={() => {}} />
      </aside>
    </main>
  )
}

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={qc}>
    <MemoryRouter>
      <Sheet />
    </MemoryRouter>
  </QueryClientProvider>,
)
