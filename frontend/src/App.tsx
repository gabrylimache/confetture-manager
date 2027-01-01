import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  CalendarDays,
  ExternalLink,
  FileDown,
  FileUp,
  ListMusic,
  Pencil,
  Plus,
  Trash2,
} from 'lucide-react'
import { lazy, Suspense, type FormEvent, useRef, useState } from 'react'
import {
  BrowserRouter,
  Link,
  Navigate,
  Outlet,
  Route,
  Routes,
  useNavigate,
} from 'react-router-dom'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Toaster } from '@/components/ui/sonner'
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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ApiError, apiFetch } from '@/lib/api'
import type { paths } from '@/lib/api-types'
import { ConfetturaCsvImportPage } from '@/pages/ConfetturaCsvImportPage'
import { ConfetturaFamiliesPage } from '@/pages/ConfetturaFamiliesPage'
import { ConfetturaStructurePage } from '@/pages/ConfetturaStructurePage'
import { PublicSetlistPage } from '@/pages/PublicSetlistPage'
import { UserConfetturaPage } from '@/pages/user/UserConfetturaPage'
import { UserHomePage } from '@/pages/user/UserHomePage'
import { UserLayout } from '@/pages/user/UserLayout'
import { ThemeProvider } from "@/components/ui/theme-provider"
import { ModeToggle } from "@/components/ui/mode-toggle"
import { NotificationBell } from "@/components/notification-bell"
import { SiteUsersSheet } from "@/components/site-users-sheet"

const ConfetturaWorkspacePage = lazy(() =>
  import('@/pages/ConfetturaWorkspacePage').then(({ ConfetturaWorkspacePage }) => ({
    default: ConfetturaWorkspacePage,
  })),
)

type AuthUser =
  paths['/api/auth/me']['get']['responses'][200]['content']['application/json']
type LoginCredentials =
  paths['/api/auth/login']['post']['requestBody']['content']['application/json']
type Confettura =
  paths['/api/confetture']['get']['responses'][200]['content']['application/json'][number]
type ConfetturaInput =
  paths['/api/confetture']['post']['requestBody']['content']['application/json']

const authQueryKey = ['auth', 'me']

async function fetchCurrentUser(): Promise<AuthUser> {
  const response = await apiFetch('/api/auth/me')
  return (await response.json()) as AuthUser
}

function LoginRoute() {
  const { data: user, error, isPending } = useQuery({
    queryKey: authQueryKey,
    queryFn: fetchCurrentUser,
  })

  if (isPending) {
    return <LoadingScreen />
  }
  if (user) {
    return <Navigate to="/admin" replace />
  }

  const serverUnavailable =
    error && !(error instanceof ApiError && error.status === 401)
  return <LoginPage serverUnavailable={Boolean(serverUnavailable)} />
}

function ProtectedRoute() {
  const { data: user, error, isPending } = useQuery({
    queryKey: authQueryKey,
    queryFn: fetchCurrentUser,
  })

  if (isPending) {
    return <LoadingScreen />
  }
  if (error instanceof ApiError && error.status === 401) {
    return <Navigate to="/admin/login" replace />
  }
  if (error) {
    return <ConnectionError />
  }
  if (!user) {
    return <Navigate to="/admin/login" replace />
  }

  return <Outlet context={user} />
}

function LoadingScreen() {
  return (
    <main className="grid min-h-svh place-items-center bg-muted/40">
      <p className="text-sm text-muted-foreground">Caricamento…</p>
    </main>
  )
}

function ConnectionError() {
  return (
    <main className="grid min-h-svh place-items-center bg-muted/40 p-6">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Servizio non disponibile</CardTitle>
          <CardDescription>
            Non è stato possibile contattare il server. Riprova tra poco.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button className="w-full" onClick={() => window.location.reload()}>
            Riprova
          </Button>
        </CardContent>
      </Card>
    </main>
  )
}

function LoginPage({ serverUnavailable }: { serverUnavailable: boolean }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const login = useMutation({
    mutationFn: async (credentials: LoginCredentials) => {
      const response = await apiFetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(credentials),
      })
      return (await response.json()) as AuthUser
    },
    onSuccess: (user) => {
      queryClient.setQueryData(authQueryKey, user)
      navigate('/admin', { replace: true })
    },
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    login.mutate({ username: username.trim(), password })
  }

  const errorMessage =
    login.error instanceof ApiError && login.error.status === 401
      ? 'Nome utente o password non validi.'
      : login.error
        ? 'Accesso non riuscito. Verifica la connessione e riprova.'
        : null

  return (
    <main className="relative grid min-h-svh place-items-center overflow-hidden bg-muted/40 px-5 py-12">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-48 left-1/2 size-[34rem] -translate-x-1/2 rounded-full bg-primary/[0.035] blur-3xl"
      />
      <div className="relative w-full max-w-[420px]">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-5 grid size-12 place-items-center rounded-2xl bg-primary text-lg font-semibold tracking-tight text-primary-foreground shadow-sm">
            C
          </div>
          <p className="text-sm font-medium tracking-wide text-muted-foreground">
            CONFETTURE MANAGER
          </p>
        </div>

        <Card className="border-border/80 shadow-xl shadow-foreground/[0.04]">
          <CardHeader className="gap-2 px-7 pt-7">
            <CardTitle className="text-2xl tracking-tight">
              Bentornato
            </CardTitle>
            <CardDescription>
              Accedi per gestire la scaletta e le assegnazioni.
            </CardDescription>
          </CardHeader>
          <CardContent className="px-7 pb-7">
            <form className="space-y-5" onSubmit={submit}>
              <div className="space-y-2">
                <Label htmlFor="username">Nome utente</Label>
                <Input
                  autoComplete="username"
                  autoFocus
                  id="username"
                  onChange={(event) => setUsername(event.target.value)}
                  placeholder="admin"
                  required
                  value={username}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="password">Password</Label>
                <Input
                  autoComplete="current-password"
                  id="password"
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type="password"
                  value={password}
                />
              </div>
              {(errorMessage || serverUnavailable) && (
                <p aria-live="polite" className="text-sm text-destructive">
                  {errorMessage ??
                    'Impossibile contattare il server. Controlla che il backend sia avviato.'}
                </p>
              )}
              <Button
                className="h-10 w-full"
                disabled={login.isPending}
                type="submit"
              >
                {login.isPending ? 'Accesso in corso…' : 'Accedi'}
              </Button>
            </form>
          </CardContent>
        </Card>

        <p className="mt-6 text-center text-xs text-muted-foreground">
          Area riservata agli organizzatori
        </p>

        <Button
          asChild
          className="mt-8 h-14 w-full text-base font-semibold"
          size="lg"
          variant="secondary"
        >
          <Link to="/">
            <ArrowLeft className="size-5" />
            Torna alle Confetture
          </Link>
        </Button>
      </div>
    </main>
  )
}

function HomePage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const user = queryClient.getQueryData<AuthUser>(authQueryKey)
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Confettura | null>(null)
  const [deleting, setDeleting] = useState<Confettura | null>(null)
  const [pendingImportBackup, setPendingImportBackup] = useState<unknown>(null)
  const [importName, setImportName] = useState('')
  const [importConflictOpen, setImportConflictOpen] = useState(false)
  const importFileInput = useRef<HTMLInputElement>(null)
  const confetture = useQuery({
    queryKey: ['confetture'],
    queryFn: async () => {
      const response = await apiFetch('/api/confetture')
      return (await response.json()) as Confettura[]
    },
  })
  const saveConfettura = useMutation({
    mutationFn: async ({
      id,
      values,
    }: {
      id?: number
      values: ConfetturaInput
    }) => {
      const response = await apiFetch(
        id === undefined ? '/api/confetture' : `/api/confetture/${id}`,
        {
          method: id === undefined ? 'POST' : 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(values),
        },
      )
      return (await response.json()) as Confettura
    },
    onSuccess: async (_confettura, variables) => {
      await queryClient.invalidateQueries({ queryKey: ['confetture'] })
      setFormOpen(false)
      setEditing(null)
      toast.success(
        variables.id === undefined
          ? 'Confettura creata.'
          : 'Modifiche salvate.',
      )
    },
  })
  const deleteConfettura = useMutation({
    mutationFn: async (id: number) => {
      await apiFetch(`/api/confetture/${id}`, { method: 'DELETE' })
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['confetture'] })
      setDeleting(null)
      toast.success('Confettura eliminata.')
    },
  })
  const importJson = useMutation({
    mutationFn: async ({
      backup,
      nameOverride,
    }: {
      backup: unknown
      nameOverride?: string
    }) => {
      const response = await apiFetch('/api/confetture/import/json', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          backup,
          ...(nameOverride ? { name_override: nameOverride } : {}),
        }),
      })
      return (await response.json()) as Confettura
    },
    onSuccess: async (confettura) => {
      await queryClient.invalidateQueries({ queryKey: ['confetture'] })
      setImportConflictOpen(false)
      setPendingImportBackup(null)
      toast.success('Backup JSON ripristinato.')
      navigate(`/admin/confetture/${confettura.id}/workspace`)
    },
    onError: (error, variables) => {
      if (
        error instanceof ApiError &&
        error.status === 409 &&
        error.message.includes('nome alternativo')
      ) {
        setPendingImportBackup(variables.backup)
        const originalName =
          typeof variables.backup === 'object' &&
          variables.backup !== null &&
          'confettura' in variables.backup &&
          typeof variables.backup.confettura === 'object' &&
          variables.backup.confettura !== null &&
          'name' in variables.backup.confettura &&
          typeof variables.backup.confettura.name === 'string'
            ? variables.backup.confettura.name
            : ''
        setImportName(`${originalName} (importata)`.slice(0, 200))
        setImportConflictOpen(true)
        return
      }
      toast.error(
        error instanceof ApiError
          ? error.message
          : 'Importazione JSON non riuscita.',
      )
    },
  })
  const logout = useMutation({
    mutationFn: async () => {
      await apiFetch('/api/auth/logout', { method: 'POST' })
    },
    onSuccess: () => {
      queryClient.setQueryData(authQueryKey, null)
      toast.success('Hai effettuato la disconnessione.')
      navigate('/admin/login', { replace: true })
    },
    onError: () => {
      toast.error('Non è stato possibile uscire. Riprova.')
    },
  })

  return (
    <main className="min-h-svh bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-xl bg-primary text-sm font-semibold text-primary-foreground">
              C
            </div>
            <span className="font-semibold tracking-tight">
              Confetture Manager
            </span>
          </div>
          <div className="flex items-center gap-4">
            <span className="hidden text-sm text-muted-foreground sm:inline">
              {user?.username}
            </span>
            <NotificationBell />
            <ModeToggle />
            <Button
              disabled={logout.isPending}
              onClick={() => logout.mutate()}
              variant="outline"
            >
              Esci
            </Button>
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-7xl px-5 py-8 sm:px-8 sm:py-20">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm font-medium text-muted-foreground">
              AREA ORGANIZZATORI
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
              Le tue Confetture
            </h1>
            <p className="mt-3 max-w-xl text-muted-foreground">
              Gestisci le scalette e le assegnazioni delle tue Confetture.
            </p>
          </div>
          <Button
            onClick={() => {
              setEditing(null)
              setFormOpen(true)
            }}
            size="lg"
          >
            <Plus aria-hidden="true" />
            Nuova Confettura
          </Button>
        </div>
        <div className="mt-6 flex flex-wrap gap-2">
          <input
            accept="application/json,.json"
            className="hidden"
            onChange={(event) => {
              const file = event.currentTarget.files?.[0]
              event.currentTarget.value = ''
              if (!file) return
              void file
                .text()
                .then((text) => {
                  const backup: unknown = JSON.parse(text)
                  importJson.mutate({ backup })
                })
                .catch((error: unknown) => {
                  toast.error(
                    error instanceof SyntaxError
                      ? 'Il file selezionato non contiene JSON valido.'
                      : 'Non è stato possibile leggere il file selezionato.',
                  )
                })
            }}
            ref={importFileInput}
            type="file"
          />
          <Button
            disabled={importJson.isPending}
            onClick={() => importFileInput.current?.click()}
            variant="outline"
          >
            <FileUp aria-hidden="true" />
            {importJson.isPending ? 'Importazione…' : 'Importa backup JSON'}
          </Button>
          <SiteUsersSheet />
        </div>

        {confetture.isPending && (
          <p className="mt-10 text-sm text-muted-foreground">
            Caricamento Confetture…
          </p>
        )}
        {confetture.error && (
          <Card className="mt-10 border-destructive/40 bg-background shadow-none">
            <CardContent className="flex flex-col gap-4 p-6 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-destructive">
                {confetture.error instanceof ApiError
                  ? confetture.error.message
                  : 'Non è stato possibile caricare le Confetture.'}
              </p>
              <Button
                onClick={() => void confetture.refetch()}
                variant="outline"
              >
                Riprova
              </Button>
            </CardContent>
          </Card>
        )}
        {confetture.data?.length === 0 && (
          <Card className="mt-10 border-dashed bg-background/70 shadow-none">
            <CardContent className="flex min-h-72 flex-col items-center justify-center px-6 py-12 text-center">
              <div
                aria-hidden="true"
                className="mb-5 grid size-14 place-items-center rounded-2xl bg-muted text-xl"
              >
                ♫
              </div>
              <h2 className="font-semibold tracking-tight">
                Le tue Confetture appariranno qui
              </h2>
              <p className="mt-2 max-w-sm text-sm leading-6 text-muted-foreground">
                Crea una Confettura per iniziare a organizzare una nuova
                scaletta.
              </p>
            </CardContent>
          </Card>
        )}
        {!!confetture.data?.length && (
          <ul className="mt-10 grid gap-4 sm:grid-cols-2">
            {confetture.data.map((confettura) => (
              <li key={confettura.id}>
                <Card className="h-full bg-background transition-shadow hover:shadow-md">
                  <CardHeader className="gap-3">
                    <div className="flex items-start justify-between gap-3">
                      <CardTitle className="text-lg leading-snug">
                        {confettura.name}
                      </CardTitle>
                      <span
                        className={
                          confettura.is_public_current
                            ? 'shrink-0 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200'
                            : 'shrink-0 rounded-full bg-muted px-2.5 py-1 text-xs font-medium text-muted-foreground'
                        }
                      >
                        {confettura.is_public_current
                          ? confettura.voting_open
                            ? 'Attuale · votazioni aperte'
                            : 'Attuale · votazioni chiuse'
                          : 'Archiviata'}
                      </span>
                    </div>
                    <CardDescription className="flex items-center gap-2">
                      <CalendarDays aria-hidden="true" className="size-4" />
                      {new Date(
                        `${confettura.event_date}T00:00:00`,
                      ).toLocaleDateString('it-IT', {
                        day: 'numeric',
                        month: 'long',
                        year: 'numeric',
                      })}
                    </CardDescription>
                    {confettura.form_url && (
                      <a
                        className="flex w-fit items-center gap-1.5 text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
                        href={confettura.form_url}
                        rel="noreferrer"
                        target="_blank"
                      >
                        Apri il modulo
                        <ExternalLink aria-hidden="true" className="size-3.5" />
                      </a>
                    )}
                  </CardHeader>
                  <CardContent className="flex flex-wrap items-center justify-end gap-2">
                    <Button
                      className="flex-1"
                      onClick={() =>
                        navigate(`/admin/confetture/${confettura.id}/workspace`)
                      }
                      size="sm"
                    >
                      Apri workspace
                    </Button>
                    <Button
                      className="flex-1"
                      onClick={() =>
                        navigate(`/admin/confetture/${confettura.id}/structure`)
                      }
                      size="sm"
                      variant="outline"
                    >
                      <ListMusic aria-hidden="true" />
                      Brani e slot
                    </Button>
                    <Button
                      className="flex-1"
                      aria-label={`Modifica ${confettura.name}`}
                      onClick={() => {
                        setEditing(confettura)
                        setFormOpen(true)
                      }}
                      size="sm"
                      variant="outline"
                    >
                      <Pencil aria-hidden="true" />
                      Modifica
                    </Button>
                    <Button
                      className="flex-1"
                      aria-label={`Elimina ${confettura.name}`}
                      onClick={() => setDeleting(confettura)}
                      size="sm"
                      variant="destructive"
                    >
                      <Trash2 aria-hidden="true" />
                      Elimina
                    </Button>
                    <Button asChild className="flex-1" size="sm" variant="outline">
                      <a
                        download
                        href={`/api/confetture/${confettura.id}/export/json`}
                      >
                        <FileDown aria-hidden="true" />
                        Esporta JSON
                      </a>
                    </Button>
                  </CardContent>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfetturaFormDialog
        confettura={editing}
        isPending={saveConfettura.isPending}
        key={`${editing?.id ?? 'new'}-${formOpen}`}
        onOpenChange={setFormOpen}
        onSave={async (values) => {
          await saveConfettura.mutateAsync({ id: editing?.id, values })
        }}
        open={formOpen}
      />

      <Dialog
        onOpenChange={(open) => {
          if (!open && !importJson.isPending) {
            setImportConflictOpen(false)
            setPendingImportBackup(null)
          }
        }}
        open={importConflictOpen}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Nome già presente</DialogTitle>
            <DialogDescription>
              Non è stato modificato alcun dato. Scegli un nome diverso per
              importare il backup come nuova Confettura.
            </DialogDescription>
          </DialogHeader>
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault()
              if (pendingImportBackup !== null) {
                importJson.mutate({
                  backup: pendingImportBackup,
                  nameOverride: importName.trim(),
                })
              }
            }}
          >
            <div className="space-y-2">
              <Label htmlFor="json-import-name">Nuovo nome</Label>
              <Input
                autoFocus
                id="json-import-name"
                maxLength={200}
                pattern=".*\S.*"
                onChange={(event) => setImportName(event.target.value)}
                required
                value={importName}
              />
            </div>
            {importJson.error && (
              <p className="text-sm text-destructive" role="alert">
                {importJson.error instanceof ApiError
                  ? importJson.error.message
                  : 'Importazione JSON non riuscita.'}
              </p>
            )}
            <DialogFooter>
              <Button
                disabled={importJson.isPending}
                onClick={() => setImportConflictOpen(false)}
                type="button"
                variant="outline"
              >
                Annulla
              </Button>
              <Button disabled={importJson.isPending} type="submit">
                {importJson.isPending ? 'Importazione…' : 'Importa con questo nome'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <AlertDialog
        onOpenChange={(open) => {
          if (!open && !deleteConfettura.isPending) setDeleting(null)
        }}
        open={deleting !== null}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Eliminare la Confettura?</AlertDialogTitle>
            <AlertDialogDescription>
              {deleting
                ? `Stai per eliminare “${deleting.name}” e tutti i dati collegati. L’operazione non si può annullare.`
                : 'L’operazione non si può annullare.'}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {deleteConfettura.error && (
            <p className="text-sm text-destructive" role="alert">
              {deleteConfettura.error instanceof ApiError
                ? deleteConfettura.error.message
                : 'Eliminazione non riuscita.'}
            </p>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleteConfettura.isPending}>
              Annulla
            </AlertDialogCancel>
            <AlertDialogAction
              disabled={deleteConfettura.isPending || deleting === null}
              onClick={(event) => {
                event.preventDefault()
                if (deleting) deleteConfettura.mutate(deleting.id)
              }}
              variant="destructive"
            >
              {deleteConfettura.isPending ? 'Eliminazione…' : 'Elimina'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </main>
  )
}

function ConfetturaFormDialog({
  confettura,
  isPending,
  onOpenChange,
  onSave,
  open,
}: {
  confettura: Confettura | null
  isPending: boolean
  onOpenChange: (open: boolean) => void
  onSave: (values: ConfetturaInput) => Promise<void>
  open: boolean
}) {
  const [name, setName] = useState(confettura?.name ?? '')
  const [eventDate, setEventDate] = useState(confettura?.event_date ?? '')
  const [formUrl, setFormUrl] = useState(confettura?.form_url ?? '')
  const [playlistUrl, setPlaylistUrl] = useState(confettura?.playlist_url ?? '')
  const [isPublicCurrent, setIsPublicCurrent] = useState(
    confettura?.is_public_current ?? false,
  )
  const [votingOpen, setVotingOpen] = useState(confettura?.voting_open ?? true)
  const [formError, setFormError] = useState<string | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    try {
      await onSave({
        name: name.trim(),
        event_date: eventDate,
        form_url: formUrl.trim() || null,
        playlist_url: playlistUrl.trim() || null,
        is_public_current: isPublicCurrent,
        voting_open: votingOpen,
      })
    } catch (saveError) {
      setFormError(
        saveError instanceof ApiError
          ? saveError.message
          : 'Salvataggio non riuscito.',
      )
    }
  }

  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {confettura ? 'Modifica Confettura' : 'Nuova Confettura'}
          </DialogTitle>
          <DialogDescription>
            Inserisci il nome, la data dell’evento e, se disponibile, il link al
            modulo.
          </DialogDescription>
        </DialogHeader>
        <form className="space-y-5" onSubmit={submit}>
          <div className="space-y-2">
            <Label htmlFor="confettura-name">Nome</Label>
            <Input
              autoFocus
              id="confettura-name"
              maxLength={200}
              onChange={(event) => setName(event.target.value)}
              required
              value={name}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="confettura-date">Data dell’evento</Label>
            <Input
              id="confettura-date"
              onChange={(event) => setEventDate(event.target.value)}
              required
              type="date"
              value={eventDate}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="confettura-form-url">URL del modulo (opzionale)</Label>
            <Input
              id="confettura-form-url"
              onChange={(event) => setFormUrl(event.target.value)}
              placeholder="https://forms.google.com/…"
              type="url"
              value={formUrl}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="confettura-playlist-url">Link della playlist (opzionale)</Label>
            <Input
              id="confettura-playlist-url"
              onChange={(event) => setPlaylistUrl(event.target.value)}
              placeholder="https://open.spotify.com/playlist/…"
              type="url"
              value={playlistUrl}
            />
            <p className="text-xs text-muted-foreground">
              Gli utenti lo vedono in alto nella pagina della Confettura.
            </p>
          </div>
          <label className="flex cursor-pointer items-start gap-3 rounded-lg border p-3">
            <input
              checked={isPublicCurrent}
              className="mt-1 size-4 accent-primary"
              onChange={(event) => setIsPublicCurrent(event.target.checked)}
              type="checkbox"
            />
            <span className="space-y-1">
              <span className="block text-sm font-medium">Attuale</span>
              <span className="block text-xs leading-5 text-muted-foreground">
                È quella che gli utenti votano e modificano. Segnarla come
                attuale archivia automaticamente quella attuale di prima.
              </span>
            </span>
          </label>
          <label className="flex cursor-pointer items-start gap-3 rounded-lg border p-3">
            <input
              checked={votingOpen}
              className="mt-1 size-4 accent-primary"
              onChange={(event) => setVotingOpen(event.target.checked)}
              type="checkbox"
            />
            <span className="space-y-1">
              <span className="block text-sm font-medium">Votazioni aperte</span>
              <span className="block text-xs leading-5 text-muted-foreground">
                Se disattivato, gli utenti non possono più inviare il form di
                voto di questa Confettura.
              </span>
            </span>
          </label>
          {formError && (
            <p className="text-sm text-destructive" role="alert">
              {formError}
            </p>
          )}
          <DialogFooter>
            <Button
              disabled={isPending}
              onClick={() => onOpenChange(false)}
              type="button"
              variant="outline"
            >
              Annulla
            </Button>
            <Button disabled={isPending} type="submit">
              {isPending ? 'Salvataggio…' : 'Salva'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function App() {
  return (
    <ThemeProvider defaultTheme="dark" storageKey="vite-ui-theme">
    <BrowserRouter>
      <Routes>
        <Route element={<ProtectedRoute />}>
          <Route element={<HomePage />} path="/admin" />
          <Route
            element={
              <Suspense fallback={<LoadingScreen />}>
                <ConfetturaWorkspacePage />
              </Suspense>
            }
            path="/admin/confetture/:id/workspace"
          />
          <Route
            element={<ConfetturaStructurePage />}
            path="/admin/confetture/:id/structure"
          />
          <Route
            element={<ConfetturaFamiliesPage />}
            path="/admin/confetture/:id/families"
          />
          <Route
            element={<ConfetturaCsvImportPage />}
            path="/admin/confetture/:id/csv"
          />
        </Route>
        <Route element={<LoginRoute />} path="/admin/login" />
        <Route element={<PublicSetlistPage />} path="/scaletta" />
        <Route element={<UserLayout />}>
          <Route element={<UserHomePage />} path="/" />
          <Route element={<UserConfetturaPage />} path="/confetture/:id" />
        </Route>
        <Route element={<Navigate replace to="/" />} path="*" />
      </Routes>
      <Toaster position="top-right" />
    </BrowserRouter>
    </ThemeProvider>
  )
}

export default App
