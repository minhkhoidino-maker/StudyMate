import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Notification = Model<'Notification'>
export type NotificationPreferences = Model<'NotificationPreferences'>

/** Get notifications (NTF-03). */
export function useNotifications() {
  return useQuery({
    queryKey: ['notifications'],
    queryFn: () => api<Notification[]>('/notifications'),
    refetchInterval: 60_000,
  })
}

/** Mark a notification as read (NTF-03). */
export function useMarkRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/notifications/${id}/read`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['notifications'] })
    },
  })
}

/** Mark all notifications as read (NTF-03). */
export function useMarkAllRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/notifications/read-all', { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['notifications'] })
    },
  })
}

/** Get notification preferences (SET-04). */
export function useNotificationPrefs() {
  return useQuery({
    queryKey: ['notification-prefs'],
    queryFn: () => api<NotificationPreferences>('/settings/notification-preferences'),
  })
}

/** Update notification preferences (SET-04). */
export function useUpdateNotificationPrefs() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'NotificationPreferencesUpdate'>) =>
      api<NotificationPreferences>('/settings/notification-preferences', { method: 'PATCH', body }),
    onSuccess: (data) => {
      qc.setQueryData(['notification-prefs'], data)
    },
  })
}
