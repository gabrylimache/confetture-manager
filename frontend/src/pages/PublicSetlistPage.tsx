import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ListMusic } from 'lucide-react'
import { Link } from 'react-router-dom'
import { SetlistView } from '@/components/setlist-view'
import { Button } from '@/components/ui/button'
import { ModeToggle } from '@/components/ui/mode-toggle'
import {
  currentSetlistKey,
  currentSetlistPdfUrl,
  fetchCurrentSetlist,
} from '@/lib/site-user'
import { useRememberPage } from '@/lib/last-page'
import { RefreshButton } from '@/pages/user/UserLayout'

// «Guarda solo la scaletta»: la scaletta pubblicata della Confettura attuale,
// in sola lettura e senza scegliere un utente (docs/06-area-utenti.md §2).
export function PublicSetlistPage() {
  useRememberPage('/scaletta')
  const { data, isPending, isError } = useQuery({
    queryKey: currentSetlistKey,
    queryFn: fetchCurrentSetlist,
    refetchOnWindowFocus: 'always',
  })
  const setlist = data?.setlist ?? null

  return (
    <main className="min-h-svh bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-5 sm:px-8">
          <Link to="/">
            <img
              alt="Confetture Jam Sessions"
              className="h-12 w-auto"
              height={192}
              src="/logo.png"
              width={243}
            />
          </Link>
          <div className="flex items-center gap-3">
            <RefreshButton />
            <ModeToggle />
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-5xl px-5 py-8 sm:px-8 sm:py-12">
        <Button asChild className="mb-6 -ml-2.5" size="sm" variant="ghost">
          <Link to="/">
            <ArrowLeft aria-hidden="true" />
            Entra con il tuo nome
          </Link>
        </Button>

        {isPending ? (
          <p aria-live="polite" className="text-muted-foreground">
            Caricamento della scaletta…
          </p>
        ) : isError ? (
          <p className="text-muted-foreground" role="status">
            Impossibile caricare la scaletta. Riprova tra poco.
          </p>
        ) : (
          <>
            {data.playlist_url ? (
              <Button asChild className="mb-6" size="sm">
                <a href={data.playlist_url} rel="noreferrer" target="_blank">
                  <ListMusic aria-hidden="true" />
                  Ascolta la playlist
                </a>
              </Button>
            ) : null}
            {setlist ? (
              <SetlistView
                data={setlist}
                generalPdfUrl={currentSetlistPdfUrl()}
                personalPdfUrl={(name) => {
                  const musician = setlist.musicians.find(
                    (item) => item.name === name,
                  )
                  return musician ? currentSetlistPdfUrl(musician.id) : undefined
                }}
              />
            ) : (
              <p className="text-muted-foreground" role="status">
                {data.confettura_name
                  ? `La scaletta di ${data.confettura_name} non è ancora stata pubblicata. Riprova più tardi.`
                  : 'Al momento non c’è una jam in programma. Riprova più tardi.'}
              </p>
            )}
          </>
        )}
      </section>
    </main>
  )
}
