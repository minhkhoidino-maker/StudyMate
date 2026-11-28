import type { ReactNode } from 'react'

import type { ChatResponse } from '../../../api/hooks/chat'
import type { QuizResult } from '../../../api/lessonTypes'
import { ActionCardView } from '../ActionCards'
import { Choices, RevisitOffer, SafetyBanner, UnitProgress, type OnChoice } from './SmallParts'
import { TermBlock } from './TermBlock'
import { TermsContext } from './terms'
import { UnitQuiz } from './UnitQuiz'

export type MessagePart = ChatResponse['parts'][number]

const KNOWN = new Set([
  'text',
  'term_block',
  'unit_progress',
  'unit_quiz',
  'action',
  'revisit_offer',
  'choices',
  'safety_banner',
])

/** The parts to draw, in order; unknown kinds from a newer server are skipped, not errors. */
export function knownParts(parts: readonly { kind: string }[] | null | undefined): MessagePart[] {
  return (parts ?? []).filter((p) => KNOWN.has(p.kind)) as MessagePart[]
}

/**
 * An answer made of typed parts (v1.17 Response.parts, docs/agents/agent1/message-parts.md).
 * `text` is the slot of the streamed Markdown answer (passed in as `text`); every other part is
 * drawn around it in the server's order. Bold/italic terms inside the text get their marks from
 * the turn's term blocks. `live` = this is the newest answer, so its chips and offers can act.
 */
export function MessageParts({
  parts,
  text,
  live,
  onChoice,
  onOpenTree,
  quizResults,
}: {
  parts: MessagePart[]
  text: ReactNode
  live: boolean
  onChoice: OnChoice
  onOpenTree?: () => void
  quizResults?: Record<string, QuizResult>
}) {
  const terms = parts.flatMap((p) => (p.kind === 'term_block' ? p.terms : []))
  const hasText = parts.some((p) => p.kind === 'text')
  return (
    <TermsContext.Provider value={terms}>
      <div className="flex flex-col gap-3">
        {parts.map((part) => {
          switch (part.kind) {
            case 'text':
              return <div key={part.id}>{text}</div>
            case 'term_block':
              return <TermBlock key={part.id} part={part} />
            case 'unit_progress':
              return <UnitProgress key={part.id} part={part} onOpenTree={onOpenTree} />
            case 'unit_quiz':
              return (
                <UnitQuiz
                  key={part.id}
                  part={part}
                  onChoice={onChoice}
                  result={quizResults?.[part.quiz_id] ?? null}
                />
              )
            case 'action':
              return <ActionCardView key={part.id} card={part.card} />
            case 'revisit_offer':
              return live ? <RevisitOffer key={part.id} part={part} onChoice={onChoice} /> : null
            case 'choices':
              return live ? <Choices key={part.id} part={part} onChoice={onChoice} /> : null
            case 'safety_banner':
              return <SafetyBanner key={part.id} part={part} />
            default:
              return null
          }
        })}
        {!hasText && text}
      </div>
    </TermsContext.Provider>
  )
}
