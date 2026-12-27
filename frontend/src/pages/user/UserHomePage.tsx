import { useQuery } from '@tanstack/react-query'
import { CalendarDays } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { fetchPublicConfetture, publicConfettureKey } from '@/lib/site-user'
import { useResetOnUnauthorized, useSiteUser } from '@/lib/site-user-hooks'

function formatDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString('it-IT', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

export function UserHomePage() {
  const user = useSiteUser()
  const confetture = useQuery({
    queryKey: publicConfettureKey,
    queryFn: fetchPublicConfetture,
  })
  useResetOnUnauthorized(confetture.error)

  return (
    <section className="mx-auto max-w-5xl px-5 py-12 sm:px-8 sm:py-16">
      <p className="text-sm font-medium text-muted-foreground">
        CIAO {user.username.toUpperCase()}
      </p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
        Le Confetture
      </h1>

      {confetture.isPending ? (
        <p className="mt-8 text-muted-foreground">Caricamento…</p>
      ) : confetture.isError ? (
        <p className="mt-8 text-muted-foreground">
          Impossibile caricare le Confetture. Riprova tra poco.
        </p>
      ) : confetture.data.length === 0 ? (
        <p className="mt-8 text-muted-foreground">
          Non ci sono ancora Confetture.
        </p>
      ) : (
        <div className="mt-8 grid gap-5 sm:grid-cols-2">
          {confetture.data.map((confettura) => {
            const isCurrent = confettura.status === 'current'
            return (
              <Link
                className={
                  'group flex min-h-44 flex-col justify-between rounded-2xl border bg-background p-6 transition hover:border-primary hover:shadow-md' +
                  (isCurrent ? ' border-primary/60 ring-1 ring-primary/30' : '')
                }
                key={confettura.id}
                to={`/confetture/${confettura.id}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <h2 className="text-xl font-semibold tracking-tight">
                    {confettura.name}
                  </h2>
                  <Badge variant={isCurrent ? 'default' : 'secondary'}>
                    {isCurrent ? 'Attuale' : 'Archiviata'}
                  </Badge>
                </div>
                <p className="mt-6 flex items-center gap-2 text-sm text-muted-foreground">
                  <CalendarDays className="size-4" />
                  {formatDate(confettura.event_date)}
                </p>
              </Link>
            )
          })}
        </div>
      )}
    </section>
  )
}
