import { ListMusic } from 'lucide-react'
import { PdfDownloadButton } from '@/components/pdf-download-button'
import { Button } from '@/components/ui/button'

// In alto nella Confettura attuale: playlist e PDF dell'ultima scaletta pubblicata.
export function ConfetturaLinks({
  confetturaId,
  playlistUrl,
  hasSetlist,
}: {
  confetturaId: number
  playlistUrl: string | null
  hasSetlist: boolean
}) {
  const pdfTitle = hasSetlist
    ? 'Ultima scaletta pubblicata dall’organizzazione'
    : 'La scaletta non è ancora stata pubblicata'
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2">
      {playlistUrl ? (
        <Button asChild size="sm">
          <a href={playlistUrl} rel="noreferrer" target="_blank">
            <ListMusic />
            Ascolta la playlist
          </a>
        </Button>
      ) : null}
      <PdfDownloadButton
        disabled={!hasSetlist}
        size="sm"
        title={pdfTitle}
        url={`/api/public/confetture/${confetturaId}/pdf`}
        variant="outline"
      >
        Scaletta (PDF)
      </PdfDownloadButton>
      <PdfDownloadButton
        disabled={!hasSetlist}
        size="sm"
        title={pdfTitle}
        url={`/api/public/confetture/${confetturaId}/pdf?mine=true`}
        variant="outline"
      >
        Solo i miei brani (PDF)
      </PdfDownloadButton>
      {!hasSetlist ? (
        <span className="text-xs text-muted-foreground">PDF disponibile quando l’organizzazione pubblica la scaletta.</span>
      ) : null}
    </div>
  )
}
