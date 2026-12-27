import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { apiFetch } from '@/lib/api'
import type { components } from '@/lib/api-types'

export type NotificationList = components['schemas']['NotificationListRead']
export type AdminNotification = components['schemas']['NotificationRead']
export type NotificationMarkRead = Partial<components['schemas']['NotificationMarkRead']>

export const notificationsKey = ['admin-notifications'] as const

export async function fetchNotifications(): Promise<NotificationList> {
  const response = await apiFetch('/api/notifications')
  return (await response.json()) as NotificationList
}

export async function markNotificationsRead(
  payload: NotificationMarkRead,
): Promise<number> {
  const response = await apiFetch('/api/notifications/read', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return ((await response.json()) as { marked: number }).marked
}

export function useNotifications() {
  return useQuery({
    queryKey: notificationsKey,
    queryFn: fetchNotifications,
    refetchInterval: 30_000,
  })
}

export function useMarkNotificationsRead() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: NotificationMarkRead) => markNotificationsRead(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: notificationsKey }),
    onError: () => toast.error('Non è stato possibile segnare come letto.'),
  })
}

const relative = new Intl.RelativeTimeFormat('it', { numeric: 'auto' })

export function timeAgo(iso: string): string {
  const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000)
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [
    ['day', 86400],
    ['hour', 3600],
    ['minute', 60],
  ]
  for (const [unit, size] of steps) {
    if (Math.abs(seconds) >= size) return relative.format(Math.round(seconds / size), unit)
  }
  return 'adesso'
}

export function notificationVerb(kind: AdminNotification['kind']): string {
  if (kind === 'first_vote') return 'ha votato'
  if (kind === 'song_proposal') return 'ha proposto una canzone'
  return 'ha aggiunto'
}
