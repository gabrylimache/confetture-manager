import { FileDown, ListMusic } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { ApiError, apiFetch } from '@/lib/api'

async function downloadPdf(url: string) {
  const response = await apiFetch(url)
  const blob = await response.blob()
  const disposition = response.headers.get('content-disposition') ?? ''
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition)
  const filename = decodeURIComponent(match?.[1] ?? match?.[2] ?? 'scaletta.pdf')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
  URL.revokeObjectURL(link.href)
}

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
  const [busy, setBusy] = useState<'full' | 'mine' | null>(null)

  async function download(kind: 'full' | 'mine') {
    setBusy(kind)
    try {
      await downloadPdf(
        `/api/public/confetture/${confetturaId}/pdf${kind === 'mine' ? '?mine=true' : ''}`,
      )
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : 'Download non riuscito.')
    } finally {
      setBusy(null)
    }
  }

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
      <Button
        disabled={!hasSetlist || busy !== null}
        onClick={() => void download('full')}
        size="sm"
        title={pdfTitle}
        variant="outline"
      >
        <FileDown />
        {busy === 'full' ? 'Scarico…' : 'Scaletta (PDF)'}
      </Button>
      <Button
        disabled={!hasSetlist || busy !== null}
        onClick={() => void download('mine')}
        size="sm"
        title={pdfTitle}
        variant="outline"
      >
        <FileDown />
        {busy === 'mine' ? 'Scarico…' : 'Solo i miei brani (PDF)'}
      </Button>
      {!hasSetlist ? (
        <span className="text-xs text-muted-foreground">PDF disponibile quando l’organizzazione pubblica la scaletta.</span>
      ) : null}
    </div>
  )
}
