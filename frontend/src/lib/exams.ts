/** Small exam helpers shared by the take, review and result pages. */

import type { Question, Source } from '../api/hooks/exams'

/** Library link that opens the file at the page and highlights one sentence (EXM-21, CHT-03). */
export function sourceLink(source: Source): string {
  return `/library?file=${source.file_id}&page=${source.page}&hl=${encodeURIComponent(source.snippet.slice(0, 160))}`
}

/** Letter of an option: 0 → "A". */
export function letter(index: number): string {
  return String.fromCharCode(65 + index)
}

/**
 * An answer as the student should read it: "True" / "False" translated, a multiple-choice
 * option with its letter ("B. stack"), else the first accepted form.
 */
export function shownAnswer(
  question: Pick<Question, 'type'> & { options?: string[] },
  value: string,
  t: (key: string) => string,
): string {
  if (question.type === 'true_false') return t(`exams.${value}`)
  const index = question.type === 'multiple_choice' ? (question.options ?? []).indexOf(value) : -1
  return index >= 0 ? `${letter(index)}. ${value}` : value.split('|')[0]
}

/**
 * Chat link for arguing a reported question (EXM-17): the chat page shows the dispute panel for
 * the question, scopes the conversation to its source file and fills in the opening message.
 */
export function disputeLink({
  question,
  mine,
  fileId,
  prompt,
}: {
  question: Pick<Question, 'id' | 'exam_id'>
  mine: string
  fileId: number | null
  prompt: string
}): string {
  const params = new URLSearchParams({
    dispute: String(question.id),
    exam: String(question.exam_id),
    prompt,
  })
  if (mine) params.set('mine', mine)
  if (fileId !== null) params.set('file', String(fileId))
  return `/chat?${params.toString()}`
}
