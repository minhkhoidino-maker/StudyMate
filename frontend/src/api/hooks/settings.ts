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
