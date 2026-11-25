import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Exam = Model<'Exam'>
/** Full question with its answer: only in results and practice feedback. */
export type Question = Model<'Question'>
/** Question on the review page: the answer is null until it was seen in practice (EXM-16). */
export type QuestionReview = Model<'QuestionReview'>
export type QuestionPublic = Model<'QuestionPublic'>
export type Attempt = Model<'AttemptPublic'>
export type AttemptMode = Model<'AttemptMode'>
export type AttemptResult = Model<'AttemptResult'>
export type Answer = Model<'Answer'>
export type AnswerFeedback = Model<'AnswerFeedback'>
export type AnswerProposal = Model<'AnswerProposal'>
export type Source = Model<'Source'>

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

/** Build an exam from the topics the student gets wrong (EXM-20). */
export function useWeakTopicExam() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'WeakExamCreate'>) =>
      api<Exam>('/exams/weak-topics', { method: 'POST', body }),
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
      qc.invalidateQueries({ queryKey: ['progress'] })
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

/** List questions for review; unverified ones come without answers (EXM-04, EXM-16). */
export function useQuestions(examId: number | null) {
  return useQuery({
    queryKey: ['questions', examId],
    queryFn: () => api<QuestionReview[]>(`/exams/${examId}/questions`),
    enabled: examId !== null,
  })
}

/** A change to one question also changes the exam's counts and the readiness numbers. */
function useQuestionChanged() {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ queryKey: ['questions'] })
    qc.invalidateQueries({ queryKey: ['exams'] })
    qc.invalidateQueries({ queryKey: ['question-source'] })
    qc.invalidateQueries({ queryKey: ['question-references'] })
    qc.invalidateQueries({ queryKey: ['progress'] })
  }
}

/** Add question to exam (EXM-05). */
export function useAddQuestion() {
  const changed = useQuestionChanged()
  return useMutation({
    mutationFn: ({ examId, body }: { examId: number; body: Model<'QuestionCreate'> }) =>
      api<QuestionReview>(`/exams/${examId}/questions`, { method: 'POST', body }),
    onSuccess: changed,
  })
}

/** Update a question that was already seen (EXM-04). */
export function useUpdateQuestion() {
  const changed = useQuestionChanged()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'QuestionUpdate'> }) =>
      api<QuestionReview>(`/questions/${id}`, { method: 'PATCH', body }),
    onSuccess: changed,
  })
}

/** Regenerate question (EXM-04). */
export function useRegenerateQuestion() {
  const changed = useQuestionChanged()
  return useMutation({
    mutationFn: (id: number) =>
      api<QuestionReview>(`/questions/${id}/regenerate`, { method: 'POST' }),
    onSuccess: changed,
  })
}

/** Delete question (EXM-04). */
export function useDeleteQuestion() {
  const changed = useQuestionChanged()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/questions/${id}`, { method: 'DELETE' }),
    onSuccess: changed,
  })
}

/** File, page and the sentence that carries the answer of a seen question (EXM-21). */
export function useQuestionSource(questionId: number | null, enabled = true) {
  return useQuery({
    queryKey: ['question-source', questionId],
    queryFn: () => api<Source>(`/questions/${questionId}/source`),
    enabled: enabled && questionId !== null,
    retry: false,
  })
}

/** Smart cross-references from a seen question to matching lecture pages (EXM-21, LIB-06). */
export function useQuestionReferences(questionId: number | null, enabled = true, limit = 3) {
  return useQuery({
    queryKey: ['question-references', questionId, limit],
    queryFn: () => api<Source[]>(`/questions/${questionId}/references?limit=${limit}`),
    enabled: enabled && questionId !== null,
    retry: false,
  })
}

/** Why the correct answer is right and the student's is not; loads when the panel opens (EXM-22). */
export function useWhy(questionId: number, answer: string, enabled: boolean) {
  return useQuery({
    queryKey: ['why', questionId, answer],
    queryFn: () =>
      api<Model<'WhyExplanation'>>(`/questions/${questionId}/why`, {
        method: 'POST',
        body: { answer },
      }),
    enabled,
    staleTime: Infinity,
    retry: false,
  })
}

/** Report a question as wrong; the named attempt stops counting it (EXM-17). */
export function useReportQuestion() {
  const qc = useQueryClient()
  const changed = useQuestionChanged()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'QuestionReport'> }) =>
      api<QuestionReview>(`/questions/${id}/report`, { method: 'POST', body }),
    onSuccess: () => {
      changed()
      qc.invalidateQueries({ queryKey: ['attempts'] })
      qc.invalidateQueries({ queryKey: ['attempt-result'] })
    },
  })
}

/** Ask the AI to answer a question again from its source; saves nothing (EXM-17). */
export function useRecheckQuestion() {
  return useMutation({
    mutationFn: (id: number) => api<AnswerProposal>(`/questions/${id}/recheck`, { method: 'POST' }),
  })
}

/** Keep the answer, fix it or drop the question (EXM-17). */
export function useResolveQuestion() {
  const changed = useQuestionChanged()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'QuestionResolve'> }) =>
      api<QuestionReview>(`/questions/${id}/resolve`, { method: 'POST', body }),
    onSuccess: changed,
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

/** Start or resume an attempt; a bare exam id means practice (EXM-06, EXM-16, EXM-18, EXM-23). */
export function useStartAttempt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (target: number | { examId: number; mode: AttemptMode }) => {
      const examId = typeof target === 'number' ? target : target.examId
      const mode: AttemptMode = typeof target === 'number' ? 'practice' : target.mode
      return api<Attempt>(`/exams/${examId}/attempts`, { method: 'POST', body: { mode } })
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['attempts'] })
      qc.invalidateQueries({ queryKey: ['exams'] })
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

/** Full questions already checked in this attempt, to show feedback again on resume (EXM-16). */
export function useRevealedQuestions(attemptId: number, enabled: boolean) {
  return useQuery({
    queryKey: ['attempt-revealed', attemptId],
    queryFn: () => api<Question[]>(`/attempts/${attemptId}/revealed`),
    enabled,
    staleTime: Infinity,
  })
}

/** Put a fresh copy of one attempt into every cached attempt list, so resume starts from it. */
function useAttemptCache() {
  const qc = useQueryClient()
  return (fresh: Attempt) =>
    qc.setQueriesData<Attempt[]>({ queryKey: ['attempts'] }, (old) =>
      old?.map((a) => (a.id === fresh.id ? fresh : a)),
    )
}

/** Save answer (EXM-07). */
export function useSaveAnswer(attemptId: number) {
  const remember = useAttemptCache()
  return useMutation({
    mutationFn: (body: Model<'AnswerSubmit'>) =>
      api<Attempt>(`/attempts/${attemptId}/answers`, { method: 'PUT', body }),
    onSuccess: remember,
  })
}

/** Practice and three-lives: grade one answer now and get the full question (EXM-16, EXM-23). */
export function useCheckAnswer(attemptId: number) {
  const qc = useQueryClient()
  const remember = useAttemptCache()
  return useMutation({
    mutationFn: (body: Model<'AnswerSubmit'>) =>
      api<AnswerFeedback>(`/attempts/${attemptId}/check`, { method: 'POST', body }),
    onSuccess: (feedback) => {
      remember(feedback.attempt)
      qc.setQueryData<Question[]>(['attempt-revealed', attemptId], (old) => [
        ...(old ?? []).filter((q) => q.id !== feedback.question.id),
        feedback.question,
      ])
      qc.invalidateQueries({ queryKey: ['questions'] })
      qc.invalidateQueries({ queryKey: ['exams'] })
      if (feedback.attempt.submitted_at) {
        qc.invalidateQueries({ queryKey: ['attempts'] })
        qc.invalidateQueries({ queryKey: ['progress'] })
      }
    },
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
      qc.invalidateQueries({ queryKey: ['questions'] })
      qc.invalidateQueries({ queryKey: ['exams'] })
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

/** Read a photo of a handwritten essay answer into text to check before grading (EXM-25). */
export function usePhotoAnswer(attemptId: number) {
  return useMutation({
    mutationFn: ({ questionId, file }: { questionId: number; file: File }) => {
      const form = new FormData()
      form.append('question_id', String(questionId))
      form.append('file', file)
      return api<Model<'OcrResult'>>(`/attempts/${attemptId}/photo`, { method: 'POST', form })
    },
  })
}

/** Use a 50/50 hint on a multiple-choice question in practice (PRG-07). */
export function useFiftyFifty(attemptId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (questionId: number) =>
      api<Model<'FiftyFifty'>>(`/attempts/${attemptId}/fifty-fifty`, {
        method: 'POST',
        body: { question_id: questionId },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['progress', 'wallet'] })
      qc.invalidateQueries({ queryKey: ['attempts'] })
    },
  })
}
