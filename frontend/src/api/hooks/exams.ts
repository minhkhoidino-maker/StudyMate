import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Exam = Model<'Exam'>
export type Question = Model<'Question'>
export type QuestionPublic = Model<'QuestionPublic'>
export type Attempt = Model<'Attempt'>
export type AttemptResult = Model<'AttemptResult'>

/** List exams (EXM-12). */
export function useExams() {
  return useQuery({
    queryKey: ['exams'],
    queryFn: () => api<Exam[]>('/exams'),
  })
}

/** Get exam by id (EXM-04). */
export function useExam(id: number | null) {
  return useQuery({
    queryKey: ['exams', id],
    queryFn: () => api<Exam>(`/exams/${id}`),
    enabled: id !== null,
  })
}

/** Create exam (EXM-03). */
export function useCreateExam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'ExamCreate'>) => api<Exam>('/exams', { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['exams'] })
    },
  })
}

/** Delete exam (LIB-10). */
export function useDeleteExam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/exams/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['exams'] })
      qc.invalidateQueries({ queryKey: ['attempts'] })
    },
  })
}

/** Duplicate exam (LIB-10). */
export function useDuplicateExam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<Exam>(`/exams/${id}/duplicate`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['exams'] })
    },
  })
}

/** List questions for exam (EXM-04). */
export function useQuestions(examId: number | null) {
  return useQuery({
    queryKey: ['questions', examId],
    queryFn: () => api<Question[]>(`/exams/${examId}/questions`),
    enabled: examId !== null,
  })
}

/** Add question to exam (EXM-05). */
export function useAddQuestion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ examId, body }: { examId: number; body: Model<'QuestionCreate'> }) =>
      api<Question>(`/exams/${examId}/questions`, { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['questions'] })
    },
  })
}

/** Update question (EXM-04). */
export function useUpdateQuestion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'QuestionUpdate'> }) =>
      api<Question>(`/questions/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['questions'] })
    },
  })
}

/** Regenerate question (EXM-04). */
export function useRegenerateQuestion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<Question>(`/questions/${id}/regenerate`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['questions'] })
    },
  })
}

/** Delete question (EXM-04). */
export function useDeleteQuestion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/questions/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['questions'] })
    },
  })
}

/** Publish exam (EXM-04). */
export function usePublishExam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<Exam>(`/exams/${id}/publish`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['exams'] })
    },
  })
}

/** Start attempt (EXM-06). */
export function useStartAttempt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (examId: number) => api<Attempt>(`/exams/${examId}/attempts`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['attempts'] })
    },
  })
}

/** Get attempt questions (EXM-06). */
export function useAttemptQuestions(attemptId: number | null) {
  return useQuery({
    queryKey: ['attempt-questions', attemptId],
    queryFn: () => api<QuestionPublic[]>(`/attempts/${attemptId}/questions`),
    enabled: attemptId !== null,
  })
}

/** Save answer (EXM-07). */
export function useSaveAnswer(attemptId: number) {
  return useMutation({
    mutationFn: (body: Model<'AnswerSubmit'>) =>
      api<Attempt>(`/attempts/${attemptId}/answers`, { method: 'PUT', body }),
  })
}

/** Submit attempt (EXM-08). */
export function useSubmitAttempt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (attemptId: number) =>
      api<AttemptResult>(`/attempts/${attemptId}/submit`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['attempts'] })
      qc.invalidateQueries({ queryKey: ['progress'] })
    },
  })
}

/** List attempts (EXM-12). */
export function useAttempts(examId?: number) {
  return useQuery({
    queryKey: ['attempts', examId ?? 'all'],
    queryFn: () => api<Attempt[]>(examId ? `/attempts?exam_id=${examId}` : '/attempts'),
  })
}

/** Get attempt result (EXM-10). */
export function useAttemptResult(attemptId: number | null) {
  return useQuery({
    queryKey: ['attempt-result', attemptId],
    queryFn: () => api<AttemptResult>(`/attempts/${attemptId}/result`),
    enabled: attemptId !== null,
  })
}

/** Retry wrong (EXM-11). */
export function useRetryWrong() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (attemptId: number) =>
      api<Exam>(`/attempts/${attemptId}/retry`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['exams'] })
    },
  })
}
