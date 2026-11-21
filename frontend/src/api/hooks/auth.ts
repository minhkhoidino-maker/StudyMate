import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import i18n, { setLanguage, type Language } from '../../i18n'
import { api, ApiError, type Model } from '../client'

export type User = Model<'UserPublic'>

export const meKey = ['auth', 'me'] as const

/**
 * SET-03: a new account takes the language the student picked on the landing page. The server
 * writes notifications and chat suggestions in the account language, so they now match the UI
 * instead of defaulting to Vietnamese. If saving fails, the account keeps its default.
 */
async function adoptUiLanguage(user: User): Promise<User> {
  const ui = i18n.language as Language
  if (user.language === ui) return user
  try {
    return await api<User>('/auth/me', { method: 'PATCH', body: { language: ui } })
  } catch {
    return user
  }
}

/** The signed-in user, or null when signed out (ACC-02). */
export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: async () => {
      try {
        return await api<User>('/auth/me')
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null
        throw e
      }
    },
    staleTime: 60_000,
  })
}

export function useSignIn() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'LoginRequest'>) =>
      api<User>('/auth/signin', { method: 'POST', body }),
    onSuccess: (user) => {
      setLanguage(user.language as Language) // SET-03: an existing account keeps its language
      qc.setQueryData(meKey, user)
    },
  })
}

export function useSignUp() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: Model<'UserCreate'>) =>
      adoptUiLanguage(await api<User>('/auth/signup', { method: 'POST', body })),
    onSuccess: (user) => qc.setQueryData(meKey, user),
  })
}

/** ACC-03: clears every cached query so private data can't be shown after sign-out. */
export function useSignOut() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/auth/signout', { method: 'POST' }),
    onSettled: () => {
      qc.clear()
      qc.setQueryData(meKey, null)
    },
  })
}

export function useUpdateMe() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'UserUpdate'>) => api<User>('/auth/me', { method: 'PATCH', body }),
    onSuccess: (user) => qc.setQueryData(meKey, user),
  })
}

/** ACC-11: one click creates a private guest account with sample data and signs it in. */
export function useGuest() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async () => adoptUiLanguage(await api<User>('/auth/guest', { method: 'POST' })),
    onSuccess: (user) => {
      qc.clear()
      qc.setQueryData(meKey, user)
    },
  })
}
