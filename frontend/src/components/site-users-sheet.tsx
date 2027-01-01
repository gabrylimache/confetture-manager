import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Trash2, TriangleAlert, UsersRound } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { toast } from 'sonner'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { ApiError, apiFetch } from '@/lib/api'
import type { components } from '@/lib/api-types'

type SiteUser = components['schemas']['AdminSiteUserRead']

function showError(error: unknown) {
  toast.error(error instanceof ApiError ? error.message : 'Operazione non riuscita.')
}

// Solo l'admin rinomina e cancella gli utenti: loro possono solo aggiungersi.
export function SiteUsersSheet() {
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState<{ id: number; name: string } | null>(null)
  const [deleting, setDeleting] = useState<SiteUser | null>(null)
  const users = useQuery({
    queryKey: ['site-users'],
    queryFn: async () =>
      (await (await apiFetch('/api/site-users')).json()) as SiteUser[],
    enabled: open,
    staleTime: 0,
  })
  const rename = useMutation({
    mutationFn: async ({ id, name }: { id: number; name: string }) => {
      await apiFetch(`/api/site-users/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: name }),
      })
    },
    onSuccess: async () => {
      setEditing(null)
      toast.success('Utente rinominato.')
      await queryClient.invalidateQueries()
    },
    onError: showError,
  })
  const remove = useMutation({
    mutationFn: async (id: number) => {
      await apiFetch(`/api/site-users/${id}`, { method: 'DELETE' })
    },
    onSuccess: async () => {
      setDeleting(null)
      toast.success('Utente cancellato.')
      await queryClient.invalidateQueries()
    },
    onError: showError,
  })
  const query = search.trim().toLocaleLowerCase('it')
  const visible = (users.data ?? []).filter((user) =>
    user.username.toLocaleLowerCase('it').includes(query),
  )

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = editing?.name.trim()
    if (editing && name) rename.mutate({ id: editing.id, name })
  }

  return (
    <>
      <Button onClick={() => setOpen(true)} variant="outline">
        <UsersRound aria-hidden="true" />
        Gestisci utenti
      </Button>
      <Sheet onOpenChange={setOpen} open={open}>
        <SheetContent className="flex w-full flex-col gap-0 p-0 sm:max-w-md">
          <SheetHeader className="border-b pr-12">
            <SheetTitle>Utenti{users.data ? ` (${users.data.length})` : ''}</SheetTitle>
            <SheetDescription>
              Rinomina o cancella chi si è registrato sul sito.
            </SheetDescription>
            <Input
              aria-label="Cerca un utente"
              className="mt-2"
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Cerca un utente…"
              value={search}
            />
          </SheetHeader>
          <div className="flex-1 overflow-y-auto p-4">
            {users.isPending ? (
              <p className="text-sm text-muted-foreground">Caricamento…</p>
            ) : users.isError ? (
              <p className="text-sm text-destructive">Impossibile caricare gli utenti.</p>
            ) : visible.length === 0 ? (
              <p className="text-sm text-muted-foreground">Nessun utente trovato.</p>
            ) : (
              <ul className="space-y-2">
                {visible.map((user) => (
                  <li className="rounded-lg border p-3" key={user.id}>
                    {editing?.id === user.id ? (
                      <form className="space-y-2" onSubmit={submit}>
                        <Input
                          aria-label={`Nuovo nome per ${user.username}`}
                          autoFocus
                          maxLength={100}
                          onChange={(event) =>
                            setEditing({ id: user.id, name: event.target.value })
                          }
                          value={editing.name}
                        />
                        <div className="flex justify-end gap-2">
                          <Button
                            disabled={rename.isPending}
                            onClick={() => setEditing(null)}
                            size="sm"
                            type="button"
                            variant="outline"
                          >
                            Annulla
                          </Button>
                          <Button
                            disabled={rename.isPending || !editing.name.trim()}
                            size="sm"
                            type="submit"
                          >
                            {rename.isPending ? 'Salvo…' : 'Salva'}
                          </Button>
                        </div>
                      </form>
                    ) : (
                      <div className="flex items-center gap-2">
                        <div className="min-w-0 flex-1">
                          <p className="font-medium wrap-anywhere">{user.username}</p>
                          <p className="text-xs text-muted-foreground">
                            {user.confetture_count === 0
                              ? 'Nessuna Confettura'
                              : user.confetture_count === 1
                                ? 'In 1 Confettura'
                                : `In ${user.confetture_count} Confetture`}
                          </p>
                        </div>
                        <Button
                          aria-label={`Rinomina ${user.username}`}
                          onClick={() => setEditing({ id: user.id, name: user.username })}
                          size="icon"
                          title="Rinomina"
                          variant="outline"
                        >
                          <Pencil aria-hidden="true" />
                        </Button>
                        <Button
                          aria-label={`Cancella ${user.username}`}
                          onClick={() => setDeleting(user)}
                          size="icon"
                          title="Cancella"
                          variant="destructive"
                        >
                          <Trash2 aria-hidden="true" />
                        </Button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </SheetContent>
      </Sheet>
      <AlertDialog
        onOpenChange={(next) => {
          if (!next && !remove.isPending) setDeleting(null)
        }}
        open={deleting !== null}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Cancellare «{deleting?.username}»?</AlertDialogTitle>
            {deleting && deleting.current_votes > 0 ? (
              <p
                className="flex items-start gap-2 rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-left text-sm"
                role="alert"
              >
                <TriangleAlert
                  aria-hidden="true"
                  className="mt-0.5 size-4 shrink-0 text-amber-500"
                />
                <span>
                  <strong>Attenzione:</strong> ha{' '}
                  {deleting.current_votes === 1
                    ? '1 voto'
                    : `${deleting.current_votes} voti`}{' '}
                  nella Confettura attuale.
                </span>
              </p>
            ) : null}
            <AlertDialogDescription>
              Sparisce dalla lista degli utenti e non può più entrare. I voti e le
              assegnazioni già presenti nelle Confetture restano. L’operazione non si
              può annullare.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={remove.isPending}>Annulla</AlertDialogCancel>
            <AlertDialogAction
              disabled={remove.isPending}
              onClick={(event) => {
                event.preventDefault()
                if (deleting) remove.mutate(deleting.id)
              }}
              variant="destructive"
            >
              {remove.isPending ? 'Cancello…' : 'Cancella utente'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
