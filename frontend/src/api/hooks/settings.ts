import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'
import { meKey, type User } from './auth'

export type Course = Model<'Course'>
export type StudyPreferences = Model<'StudyPreferences'>

/** List courses (SET-01). */
export function useCourses(includeArchived = false) {
  return useQuery({
    queryKey: ['courses', includeArchived],
    queryFn: () => api<Course[]>(includeArchived ? '/courses?include_archived=true' : '/courses'),
  })
}

/** Create a course (SET-01). */
export function useCreateCourse() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'CourseCreate'>) => api<Course>('/courses', { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['courses'] })
    },
  })
}

/** Update a course (SET-01). */
export function useUpdateCourse() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'CourseUpdate'> }) =>
      api<Course>(`/courses/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['courses'] })
    },
  })
}

/** Get study preferences (SET-02). */
export function useStudyPrefs() {
  return useQuery({
    queryKey: ['study-prefs'],
    queryFn: () => api<StudyPreferences>('/settings/study-preferences'),
  })
}

/** Update study preferences (SET-02). */
export function useUpdateStudyPrefs() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'StudyPreferencesUpdate'>) =>
      api<StudyPreferences>('/settings/study-preferences', { method: 'PATCH', body }),
    onSuccess: (data) => {
      qc.setQueryData(['study-prefs'], data)
    },
  })
}

/** Change email (ACC-07). */
export function useChangeEmail() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'EmailChange'>) => api<User>('/auth/email', { method: 'POST', body }),
    onSuccess: (user) => {
      qc.setQueryData(meKey, user)
    },
  })
}

/** Delete account (ACC-10). */
export function useDeleteAccount() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'AccountDelete'>) =>
      api<void>('/account/delete', { method: 'POST', body }),
    onSuccess: () => {
      qc.clear()
      qc.setQueryData(meKey, null)
    },
  })
}

/** Forgot password (ACC-05). */
export function useForgotPassword() {
  return useMutation({
    mutationFn: (body: Model<'PasswordForgot'>) =>
      api<unknown>('/auth/password/forgot', { method: 'POST', body }),
  })
}

/** Reset password (ACC-05). */
export function useResetPassword() {
  return useMutation({
    mutationFn: (body: Model<'PasswordReset'>) =>
      api<void>('/auth/password/reset', { method: 'POST', body }),
  })
}

/** Demo login (ACC-08). */
export function useDemo() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<User>('/auth/demo', { method: 'POST' }),
    onSuccess: (user) => {
      qc.clear()
      qc.setQueryData(meKey, user)
    },
  })
}

/** Export account data (ACC-10). */
export const exportUrl = '/api/v1/account/export'

export type AiUsage = Model<'AiUsage'>
export type AiProviderUsage = Model<'AiProviderUsage'>
export type AiFeatureUsage = Model<'AiFeatureUsage'>

/** Tokens the student's chats used today and in the last 7 days, per AI service (SET-05). */
export function useAiUsage() {
  return useQuery({ queryKey: ['ai-usage'], queryFn: () => api<AiUsage>('/settings/ai-usage') })
}

export type AiKey = Model<'AiKeyPublic'>
export type AiKeyProvider = Model<'AiKeyProvider'>
const aiKeyKey = ['ai-key']

/** The student's own AI key, or null (IDEA-005). */
export function useAiKey() {
  return useQuery({ queryKey: aiKeyKey, queryFn: () => api<AiKey | null>('/settings/ai-key') })
}

/** Test and save a key; the server stores it only if it works (IDEA-005). */
export function useSaveAiKey() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'AiKeyCreate'>) =>
      api<AiKey>('/settings/ai-key', { method: 'PUT', body }),
    onSuccess: (data) => qc.setQueryData(aiKeyKey, data),
  })
}

/** Use another model of the saved key (IDEA-005). */
export function useSetAiModel() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (model: string) =>
      api<AiKey>('/settings/ai-key', { method: 'PATCH', body: { model } }),
    onSuccess: (data) => qc.setQueryData(aiKeyKey, data),
  })
}

/** Call the saved key once and record whether it works (IDEA-005). */
export function useTestAiKey() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<AiKey>('/settings/ai-key/test', { method: 'POST' }),
    onSuccess: (data) => qc.setQueryData(aiKeyKey, data),
  })
}

/** Forget the saved key (IDEA-005). */
export function useDeleteAiKey() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/settings/ai-key', { method: 'DELETE' }),
    onSuccess: () => qc.setQueryData(aiKeyKey, null),
  })
}

export function useChangePassword() {
  return useMutation({
    mutationFn: (body: {
      current_password: string
      new_password: string
    }) =>
      api<void>('/auth/password/change', {
        method: 'POST',
        body,
      }),
  })
}
