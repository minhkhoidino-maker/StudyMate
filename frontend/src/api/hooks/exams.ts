import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Exam = Model<'Exam'>
export type Attempt = Model<'AttemptPublic'>
export type AttemptResult = Model<'AttemptResult'>
export type QuestionPublic = Model<'QuestionPublic'>

export function useExams() {
  return useQuery({ queryKey: ['exams'], queryFn: () => api<Exam[]>('/exams') })
}

export function useAttempts() {
  return useQuery({ queryKey: ['attempts'], queryFn: () => api<Attempt[]>('/attempts') })
}

/** Generate an exam from Books, a whole Course or chosen assets (EXM-01, A07, A09). */
export function useCreateExam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'ExamCreate'>) => api<Exam>('/exams', { method: 'POST', body }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['exams'] }),
  })
}

/** An exam from the student's weak topics (A08). */
export function useWeakExam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'WeakExamCreate'>) =>
      api<Exam>('/exams/weak-topics', { method: 'POST', body }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['exams'] }),
  })
}

export function useStartExam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ examId, mode }: { examId: number; mode: Model<'AttemptMode'> }) =>
      api<Attempt>(`/exams/${examId}/attempts`, { method: 'POST', body: { mode } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['attempts'] }),
  })
}

export function useAttemptQuestions(attemptId: number | null) {
  return useQuery({
    queryKey: ['attempt', attemptId, 'questions'],
    queryFn: () => api<QuestionPublic[]>(`/attempts/${attemptId}/questions`),
    enabled: attemptId !== null,
  })
}

/** Save one answer with its certainty (A21); nothing is graded yet. */
export function useSaveAnswer(attemptId: number | null) {
  return useMutation({
    mutationFn: (body: Model<'AnswerSubmit'>) =>
      api<Attempt>(`/attempts/${attemptId}/answers`, { method: 'PUT', body }),
  })
}

/** Submit: rules first, AI only for open answers (A16). */
export function useSubmitAttempt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (attemptId: number) =>
      api<AttemptResult>(`/attempts/${attemptId}/submit`, { method: 'POST' }),
    onSuccess: (r) => {
      qc.setQueryData(['attempt', r.attempt.id, 'result'], r)
      for (const k of ['attempts', 'progress', 'today', 'plan', 'book-cards'])
        void qc.invalidateQueries({ queryKey: [k] })
    },
  })
}

export function useResult(attemptId: number | null) {
  return useQuery({
    queryKey: ['attempt', attemptId, 'result'],
    queryFn: () => api<AttemptResult>(`/attempts/${attemptId}/result`),
    enabled: attemptId !== null,
  })
}

export function useFeltLevel() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ examId, level }: { examId: number; level: number }) =>
      api<Exam>(`/exams/${examId}/felt-level`, { method: 'PUT', body: { felt_level: level } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['exams'] }),
  })
}

export function useWhy() {
  return useMutation({
    mutationFn: ({ id, answer }: { id: number; answer: string }) =>
      api<Model<'WhyExplanation'>>(`/questions/${id}/why`, { method: 'POST', body: { answer } }),
  })
}

export function useReport() {
  return useMutation({
    mutationFn: ({ id, ...body }: Model<'QuestionReport'> & { id: number }) =>
      api<unknown>(`/questions/${id}/report`, { method: 'POST', body }),
  })
}

export function useSource(id: number | null) {
  return useQuery({
    queryKey: ['question', id, 'source'],
    queryFn: () => api<Model<'Source'>>(`/questions/${id}/source`),
    enabled: id !== null,
  })
}
