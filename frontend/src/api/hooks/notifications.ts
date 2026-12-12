import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Notification = Model<'Notification'>
export type NotificationPrefs = Model<'NotificationPreferences'>

const key = ['notifications'] as const
const prefsKey = ['notification-preferences'] as const

/** The bell's list; reading it also runs the lazy jobs (reminders, A23 timing) (NTF-01). */
export function useNotifications() {
  return useQuery({
    queryKey: key,
    queryFn: () => api<Notification[]>('/notifications'),
    refetchInterval: 60_000,
  })
}

/** Mark one notification read (NTF-02). */
export function useReadNotification() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<Notification>(`/notifications/${id}/read`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  })
}

/** Mark every notification read (NTF-02). */
export function useReadAllNotifications() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/notifications/read-all', { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  })
}

/** Notification settings, kept in one place: the bell's pop-up (Q4 decision 2026-12-10). */
export function useNotificationPrefs() {
  return useQuery({
    queryKey: prefsKey,
    queryFn: () => api<NotificationPrefs>('/settings/notification-preferences'),
  })
}

export function useUpdateNotificationPrefs() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'NotificationPreferencesUpdate'>) =>
      api<NotificationPrefs>('/settings/notification-preferences', { method: 'PATCH', body }),
    onSuccess: (data) => qc.setQueryData(prefsKey, data),
  })
}
