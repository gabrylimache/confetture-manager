import { Bell, CheckCheck, ExternalLink } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import {
  type AdminNotification,
  notificationVerb,
  timeAgo,
  useMarkNotificationsRead,
  useNotifications,
} from '@/lib/notifications'
import { cn } from '@/lib/utils'

/** Vero quando si è scesi nella pagina e si torna un po' su. */
function useScrolledUp(): boolean {
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    let last = window.scrollY
    const onScroll = () => {
      const y = window.scrollY
      if (y < 100) setVisible(false)
      // Qualche pixel di tolleranza: il dito non è mai fermo.
      else if (Math.abs(y - last) < 8) return
      else setVisible(y < last)
      last = y
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])
  return visible
}

// Pannello notifiche dell'admin: voti e aggiunte degli utenti (richiesta 2026-12-27).
export function NotificationBell() {
  const [open, setOpen] = useState(false)
  const [showRead, setShowRead] = useState(false)
  const notifications = useNotifications()
  const markRead = useMarkNotificationsRead()
  // In cima sta nell'intestazione; più giù compare appena si risale.
  const floating = useScrolledUp()
  const unread = notifications.data?.unread_count ?? 0
  const items = (notifications.data?.items ?? []).filter(
    (item) => showRead || item.read_at === null,
  )
  const groups = new Map<number, { name: string; items: AdminNotification[] }>()
  for (const item of items) {
    const group = groups.get(item.confettura_id) ?? {
      name: item.confettura_name,
      items: [],
    }
    group.items.push(item)
    groups.set(item.confettura_id, group)
  }

  return (
    <>
      <span className="size-9 shrink-0">
        <Button
          aria-label={unread ? `Notifiche: ${unread} da leggere` : 'Notifiche'}
          className={cn(
            floating
              ? 'fixed top-[calc(env(safe-area-inset-top)+0.75rem)] right-4 z-40 bg-background shadow-lg animate-in fade-in slide-in-from-top-4 dark:bg-background'
              : 'relative',
          )}
          onClick={() => setOpen(true)}
          size="icon"
          title="Notifiche"
          variant="outline"
        >
          <Bell aria-hidden="true" />
          {unread > 0 && (
            <span className="absolute -top-1.5 -right-1.5 grid h-5 min-w-5 place-items-center rounded-full bg-primary px-1 text-[11px] font-semibold text-primary-foreground tabular-nums">
              {unread > 99 ? '99+' : unread}
            </span>
          )}
        </Button>
      </span>
      <Sheet onOpenChange={setOpen} open={open}>
        <SheetContent className="flex w-full flex-col gap-0 p-0 sm:max-w-md">
          <SheetHeader className="border-b">
            <SheetTitle>Notifiche</SheetTitle>
            <SheetDescription>
              {unread === 0
                ? 'Niente da leggere.'
                : unread === 1
                  ? '1 novità da leggere.'
                  : `${unread} novità da leggere.`}
            </SheetDescription>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
              <label className="flex items-center gap-2 text-sm">
                <input
                  checked={showRead}
                  className="size-4 accent-primary"
                  onChange={(event) => setShowRead(event.target.checked)}
                  type="checkbox"
                />
                Mostra anche le già lette
              </label>
              <Button
                disabled={unread === 0 || markRead.isPending}
                onClick={() => markRead.mutate({ all: true })}
                size="sm"
                variant="outline"
              >
                <CheckCheck aria-hidden="true" />
                Segna tutte lette
              </Button>
            </div>
          </SheetHeader>
          <div className="flex-1 space-y-6 overflow-y-auto p-4">
            {notifications.isPending && (
              <p className="text-sm text-muted-foreground">Caricamento…</p>
            )}
            {!notifications.isPending && items.length === 0 && (
              <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
                {showRead ? 'Ancora nessuna notifica.' : 'Sei in pari: nessuna novità.'}
              </p>
            )}
            {[...groups.entries()].map(([confetturaId, group]) => (
              <section className="space-y-2" key={confetturaId}>
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold">{group.name}</h3>
                  <Button asChild size="xs" variant="ghost">
                    <Link
                      onClick={() => setOpen(false)}
                      to={`/admin/confetture/${confetturaId}/workspace`}
                    >
                      Workspace
                      <ExternalLink aria-hidden="true" />
                    </Link>
                  </Button>
                </div>
                <ul className="space-y-2">
                  {group.items.map((item) => (
                    <NotificationItem
                      item={item}
                      key={item.id}
                      onMarkRead={() => markRead.mutate({ notification_ids: [item.id] })}
                      onOpen={() => setOpen(false)}
                      pending={markRead.isPending}
                    />
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </SheetContent>
      </Sheet>
    </>
  )
}

function NotificationItem({
  item,
  pending,
  onMarkRead,
  onOpen,
}: {
  item: AdminNotification
  pending: boolean
  onMarkRead: () => void
  onOpen: () => void
}) {
  const isUnread = item.read_at === null
  const firstSong = item.song_ids[0]
  return (
    <li
      className={cn(
        'rounded-lg border p-3 text-sm',
        isUnread ? 'border-primary/40 bg-primary/5' : 'opacity-70',
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="flex items-center gap-2">
          {isUnread && (
            <span aria-label="Da leggere" className="size-2 shrink-0 rounded-full bg-primary" />
          )}
          <span>
            <strong>{item.musician_name}</strong>{' '}
            {notificationVerb(item.kind)}
          </span>
        </p>
        <time
          className="shrink-0 text-xs text-muted-foreground"
          dateTime={item.created_at}
          title={new Date(item.created_at).toLocaleString('it-IT')}
        >
          {timeAgo(item.created_at)}
        </time>
      </div>
      {item.details.length > 0 ? (
        <ul className="mt-1.5 space-y-0.5 text-muted-foreground">
          {item.details.map((line) => (
            <li className="break-words" key={line}>
              {line}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1.5 text-muted-foreground">Nessuno strumento scelto.</p>
      )}
      <div className="mt-2 flex flex-wrap gap-1.5">
        {firstSong !== undefined && (
          <Button asChild size="xs" variant="outline">
            <Link
              onClick={onOpen}
              to={
                item.kind === 'song_proposal'
                  ? `/admin/confetture/${item.confettura_id}/workspace#workspace-proposals`
                  : `/admin/confetture/${item.confettura_id}/workspace#workspace-song-${firstSong}`
              }
            >
              {item.kind === 'song_proposal' ? 'Vedi le proposte' : 'Apri il brano'}
            </Link>
          </Button>
        )}
        {isUnread && (
          <Button disabled={pending} onClick={onMarkRead} size="xs" variant="ghost">
            <CheckCheck aria-hidden="true" />
            Segna letta
          </Button>
        )}
      </div>
    </li>
  )
}
