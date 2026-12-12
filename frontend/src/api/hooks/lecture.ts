import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Lecture = Model<'Lecture'>
export type LectureView = Model<'LectureView'>
export type QuizView = Model<'QuizSessionView'>
export type QuizFeedback = Model<'QuizFeedback'>

export function useLectures(bookId?: number) {
  return useQuery({
    queryKey: ['lectures', bookId ?? 'all'],
    queryFn: () => api<Lecture[]>(`/lectures${bookId ? `?book_id=${bookId}` : ''}`),
  })
}

export function useLecture(id: number | null) {
  return useQuery({
    queryKey: ['lectures', 'one', id],
    queryFn: () => api<LectureView>(`/lectures/${id}`),
    enabled: id !== null,
  })
}

export function useUpdateLecture() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Model<'LectureUpdate'> & { id: number }) =>
      api<Lecture>(`/lectures/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['lectures'] })
      void qc.invalidateQueries({ queryKey: ['plan'] })
    },
  })
}

export function useDeleteLecture() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/lectures/${id}`, { method: 'DELETE' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['lectures'] }),
  })
}

export function useRebuildLecture() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<LectureView>(`/lectures/${id}/rebuild`, { method: 'POST' }),
    onSuccess: (v) => qc.setQueryData(['lectures', 'one', v.lecture.id], v),
  })
}

/** Mark a lesson done or not (A12). */
export function useLessonStatus(lectureId: number | null) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, status }: { id: number; status: Model<'LectureLessonStatus'> }) =>
      api<Model<'LectureLesson'>>(`/lessons/${id}`, { method: 'PATCH', body: { status } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['lectures', 'one', lectureId] })
      void qc.invalidateQueries({ queryKey: ['progress'] })
    },
  })
}

/** "Explain this spot": the AI writes into the asset's AI column (A12, explain_spot). */
export function useExplainSpot() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'ExplainRequest'>) =>
      api<Model<'Asset'>>('/lectures/explain', { method: 'POST', body }),
    onSuccess: (a) => qc.setQueryData(['asset', a.id], a),
  })
}

export function useGuidedHint() {
  return useMutation({
    mutationFn: (body: Model<'GuidedHintRequest'>) =>
      api<Model<'GuidedHint'>>('/lectures/guided-hint', { method: 'POST', body }),
  })
}

/** A cram drill (lecture) or a unit quiz: both are exams taken on the Exams page. */
export function useCram() {
  return useMutation({
    mutationFn: (lectureId: number) =>
      api<Model<'Exam'>>(`/lectures/${lectureId}/cram`, { method: 'POST' }),
  })
}

export function useUnitQuiz() {
  return useMutation({
    mutationFn: (unitId: number) => api<Model<'Exam'>>(`/units/${unitId}/quiz`, { method: 'POST' }),
  })
}

/** Quiz game (A14). */
export function useStartQuiz() {
  return useMutation({
    mutationFn: (body: Model<'QuizStart'>) => api<QuizView>('/quiz', { method: 'POST', body }),
  })
}

/** A quiz session; polled while its questions are being prepared. */
export function useQuizSession(id: number | null) {
  return useQuery({
    queryKey: ['quiz', 'session', id],
    queryFn: () => api<QuizView>(`/quiz/sessions/${id}`),
    enabled: id !== null,
    refetchInterval: (q) => (q.state.data?.session.status === 'preparing' ? 1500 : false),
  })
}

export function useQuizBegin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<QuizView>(`/quiz/sessions/${id}/start`, { method: 'POST' }),
    onSuccess: (v) => qc.setQueryData(['quiz', 'session', v.session.id], v),
  })
}

export function useQuizAnswer() {
  return useMutation({
    mutationFn: ({ id, ...body }: Model<'QuizAnswer'> & { id: number }) =>
      api<QuizFeedback>(`/quiz/sessions/${id}/answer`, { method: 'POST', body }),
  })
}

export function useQuizLeave() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) =>
      api<Model<'QuizSummary'>>(`/quiz/sessions/${id}/leave`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['quiz'] })
      void qc.invalidateQueries({ queryKey: ['progress'] })
    },
  })
}

/** Start an attempt of an exam (cram drill, unit quiz, built exam). */
export function useStartAttempt() {
  return useMutation({
    mutationFn: (examId: number) =>
      api<Model<'AttemptPublic'>>(`/exams/${examId}/attempts`, { method: 'POST', body: {} }),
  })
}
