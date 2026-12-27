import { useQuery } from '@tanstack/react-query'
import { SetlistView } from '@/components/setlist-view'
import { ModeToggle } from '@/components/ui/mode-toggle'
import { fetchPublicManifest, publicAssetUrl } from '@/lib/public-setlist'

// Copia della pagina di confetture-pubblico, letta da public-site/latest.json.
export function PublicSetlistPage() {
  const { data: manifest, isPending, isError } = useQuery({
    queryKey: ['public-site', 'latest'],
    queryFn: fetchPublicManifest,
  })

  return (
    <main className="min-h-svh bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-xl bg-primary text-sm font-semibold text-primary-foreground">
              C
            </div>
            <span className="font-semibold tracking-tight">Confetture</span>
          </div>
          <ModeToggle />
        </div>
      </header>

      <section className="mx-auto max-w-4xl px-5 py-12 sm:px-8 sm:py-16">
        {isPending ? (
          <p aria-live="polite" className="text-muted-foreground">
            Caricamento della scaletta…
          </p>
        ) : null}
        {isError ? (
          <p className="text-muted-foreground" role="status">
            La scaletta non è ancora disponibile. Riprova più tardi.
          </p>
        ) : null}
        {manifest ? (
          <SetlistView
            data={manifest}
            generalPdfUrl={publicAssetUrl(
              manifest.pdfs?.general ?? 'pdfs/scaletta-generale.pdf',
            )}
            personalPdfUrl={(name) => {
              const path = manifest.pdfs?.by_musician?.[name]
              return path ? publicAssetUrl(path) : undefined
            }}
          />
        ) : null}
      </section>
    </main>
  )
}
