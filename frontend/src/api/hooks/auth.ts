import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, ApiError, type Model } from '../client'

export type User = Model<'UserPublic'>

export const meKey = ['me'] as const

/** The signed-in user, or null when signed out (ACC-02). */
export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: async (): Promise<User | null> => {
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

/** Sign in (ACC-02). */
export function useSignIn() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'LoginRequest'>) =>
      api<User>('/auth/signin', { method: 'POST', body }),
    onSuccess: (user) => {
      qc.clear()
      qc.setQueryData(meKey, user)
    },
  })
}

/** Create an account (ACC-01). */
export function useSignUp() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'UserCreate'>) => api<User>('/auth/signup', { method: 'POST', body }),
    onSuccess: (user) => {
      qc.clear()
      qc.setQueryData(meKey, user)
    },
  })
}

/** Sign out (ACC-03). */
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

/** Change profile, language, theme, learner level or the No-AI switch (ACC-05, SET-03). */
export function useUpdateMe() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'UserUpdate'>) => api<User>('/auth/me', { method: 'PATCH', body }),
    onSuccess: (user) => {
      qc.setQueryData(meKey, user)
    },
  })
}
