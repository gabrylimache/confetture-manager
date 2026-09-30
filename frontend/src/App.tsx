import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import {
  BrowserRouter,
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
import { ApiError, apiFetch } from '@/lib/api'
import type { paths } from '@/lib/api-types'

type AuthUser =
  paths['/api/auth/me']['get']['responses'][200]['content']['application/json']
type LoginCredentials =
  paths['/api/auth/login']['post']['requestBody']['content']['application/json']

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
    return <Navigate to="/" replace />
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
    return <Navigate to="/login" replace />
  }
  if (error) {
    return <ConnectionError />
  }
  if (!user) {
    return <Navigate to="/login" replace />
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
      navigate('/', { replace: true })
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
      </div>
    </main>
  )
}

function HomePage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const user = queryClient.getQueryData<AuthUser>(authQueryKey)
  const logout = useMutation({
    mutationFn: async () => {
      await apiFetch('/api/auth/logout', { method: 'POST' })
    },
    onSuccess: () => {
      queryClient.setQueryData(authQueryKey, null)
      toast.success('Hai effettuato la disconnessione.')
      navigate('/login', { replace: true })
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

      <section className="mx-auto max-w-6xl px-5 py-14 sm:px-8 sm:py-20">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm font-medium text-muted-foreground">
              AREA ORGANIZZATORI
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
              Le tue Confetture
            </h1>
            <p className="mt-3 max-w-xl text-muted-foreground">
              Qui troverai le scalette e le assegnazioni delle tue prossime
              Confetture.
            </p>
          </div>
          <Button disabled size="lg">
            Nuova Confettura
          </Button>
        </div>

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
              Quando la creazione sarà disponibile, potrai iniziare una nuova
              scaletta e organizzare le assegnazioni.
            </p>
          </CardContent>
        </Card>
      </section>
    </main>
  )
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<ProtectedRoute />}>
          <Route element={<HomePage />} path="/" />
        </Route>
        <Route element={<LoginRoute />} path="/login" />
        <Route element={<Navigate replace to="/" />} path="*" />
      </Routes>
      <Toaster position="top-right" />
    </BrowserRouter>
  )
}

export default App
