import { useIsFetching, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ListMusic, RefreshCw } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { useRememberPage } from '@/lib/last-page'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ModeToggle } from '@/components/ui/mode-toggle'
import { ApiError } from '@/lib/api'
import {
  createSiteUser,
  fetchSiteSession,
  fetchSiteUsers,
  leaveSiteUser,
  selectSiteUser,
  siteSessionKey,
  siteUsersKey,
} from '@/lib/site-user'

function UserPicker() {
  const queryClient = useQueryClient()
  const [username, setUsername] = useState('')
  const users = useQuery({ queryKey: siteUsersKey, queryFn: fetchSiteUsers })

  const create = useMutation({
    mutationFn: createSiteUser,
    onSuccess: async (user) => {
      setUsername('')
      await queryClient.invalidateQueries({ queryKey: siteUsersKey })
      toast.success(`${user.username} aggiunto alla lista.`)
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : 'Utente non aggiunto.',
      )
    },
  })
  const select = useMutation({
    mutationFn: selectSiteUser,
    // Ricarica completa: nessun dato dell'utente precedente resta a schermo.
    onSuccess: () => window.location.reload(),
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : 'Accesso non riuscito.',
      )
      void queryClient.invalidateQueries({ queryKey: siteUsersKey })
    },
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = username.trim()
    if (value) create.mutate(value)
  }

  return (
    <Dialog open>
      <DialogContent
        className="sm:max-w-md"
        onEscapeKeyDown={(event) => event.preventDefault()}
        onInteractOutside={(event) => event.preventDefault()}
        showCloseButton={false}
      >
        <DialogHeader>
          <DialogTitle>Chi sei?</DialogTitle>
          <DialogDescription>
            Scegli il tuo nome dalla lista, oppure aggiungilo se non c'è.
          </DialogDescription>
        </DialogHeader>

        <div className="max-h-72 overflow-y-auto rounded-lg border">
          {users.isPending ? (
            <p className="p-4 text-sm text-muted-foreground">Caricamento…</p>
          ) : users.isError ? (
            <p className="p-4 text-sm text-muted-foreground">
              Impossibile caricare gli utenti. Riprova tra poco.
            </p>
          ) : users.data.length === 0 ? (
            <p className="p-4 text-sm text-muted-foreground">
              Nessun utente ancora: aggiungi il tuo nome qui sotto.
            </p>
          ) : (
            <ul className="divide-y">
              {users.data.map((user) => (
                <li key={user.id}>
                  <button
                    className="w-full px-4 py-3 text-left wrap-anywhere text-sm hover:bg-muted disabled:opacity-50"
                    disabled={select.isPending || select.isSuccess}
                    onClick={() => select.mutate(user.id)}
                    type="button"
                  >
                    {user.username}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <Button asChild className="w-full" variant="secondary">
          <Link to="/scaletta">
            <ListMusic aria-hidden="true" />
            Guarda solo la scaletta
          </Link>
        </Button>

        <form className="flex flex-col gap-2" onSubmit={submit}>
          <Label htmlFor="new-username">Aggiungi un utente</Label>
          <div className="flex gap-2">
            <Input
              autoComplete="off"
              id="new-username"
              maxLength={100}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="Il tuo nome"
              value={username}
            />
            <Button disabled={create.isPending || !username.trim()} type="submit">
              Aggiungi
            </Button>
          </div>
        </form>

        <div className="flex justify-end">
          <Link
            className="text-xs text-muted-foreground underline-offset-4 hover:underline"
            to="/admin/login"
          >
            Area admin
          </Link>
        </div>
      </DialogContent>
    </Dialog>
  )
}

// Da telefono non c'è un modo comodo per ricaricare: ricarica i dati della pagina.
export function RefreshButton() {
  const queryClient = useQueryClient()
  const fetching = useIsFetching() > 0
  return (
    <Button
      aria-label="Aggiorna la pagina"
      className="sm:hidden"
      disabled={fetching}
      onClick={() =>
        void queryClient
          .refetchQueries({ type: 'active' }, { throwOnError: true })
          .then(
            () => toast.success('Pagina aggiornata.'),
            () => toast.error('Aggiornamento non riuscito. Controlla la connessione.'),
          )
      }
      size="icon"
      title="Aggiorna"
      variant="outline"
    >
      <RefreshCw className={fetching ? 'animate-spin' : undefined} />
    </Button>
  )
}

// Layout dell'area utenti: senza utente in sessione mostra solo la modale (06 §2).
export function UserLayout() {
  const { pathname } = useLocation()
  useRememberPage(pathname === '/' ? '/' : null)
  const session = useQuery({ queryKey: siteSessionKey, queryFn: fetchSiteSession })
  const leave = useMutation({
    mutationFn: leaveSiteUser,
    onSuccess: () => window.location.reload(),
  })
  const user = session.data?.user ?? null

  return (
    <main className="min-h-svh bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-5 sm:px-8">
          <Link className="flex items-center gap-3" to="/">
            <img
              alt="Confetture Jam Sessions"
              className="h-12 w-auto"
              height={192}
              src="/logo.png"
              width={243}
            />
          </Link>
          <div className="flex items-center gap-3">
            {user ? (
              <>
                <span className="hidden text-sm text-muted-foreground sm:inline">
                  {user.username}
                </span>
                <Button
                  disabled={leave.isPending}
                  onClick={() => leave.mutate()}
                  size="sm"
                  variant="outline"
                >
                  Cambia utente
                </Button>
              </>
            ) : null}
            <RefreshButton />
            <ModeToggle />
          </div>
        </div>
      </header>

      {session.isPending ? (
        <p className="p-10 text-center text-sm text-muted-foreground">
          Caricamento…
        </p>
      ) : session.isError ? (
        <p className="p-10 text-center text-sm text-muted-foreground">
          Server non raggiungibile. Riprova tra poco.
        </p>
      ) : user ? (
        <Outlet context={user} />
      ) : (
        <UserPicker />
      )}
    </main>
  )
}
