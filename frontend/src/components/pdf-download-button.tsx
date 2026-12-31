import { FileDown } from 'lucide-react'
import { type ComponentProps, useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ApiError, apiFetch } from '@/lib/api'

type PdfStyle = 'bw' | 'color'

const STYLES: { value: PdfStyle; label: string; hint: string; swatch: string }[] = [
  {
    value: 'bw',
    label: 'Bianco e nero',
    hint: 'Pulita e leggera, ideale da stampare',
    swatch: 'bg-white',
  },
  {
    value: 'color',
    label: 'A colori',
    hint: 'Con il logo e i colori di Confetture',
    swatch: 'bg-linear-to-br from-[#87ceeb] via-[#ffc0cb] to-[#ffff00]',
  },
]

async function downloadPdf(url: string, style: PdfStyle) {
  const response = await apiFetch(`${url}${url.includes('?') ? '&' : '?'}style=${style}`)
  const blob = await response.blob()
  const disposition = response.headers.get('content-disposition') ?? ''
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition)
  const filename = decodeURIComponent(match?.[1] ?? match?.[2] ?? 'scaletta.pdf')

  // Nell'app installata su iPhone i download non sono affidabili: si usa il
  // foglio di condivisione, da cui si salva in File o si stampa.
  if ('standalone' in navigator && navigator.standalone === true) {
    const file = new File([blob], filename, { type: 'application/pdf' })
    if (navigator.canShare?.({ files: [file] })) {
      try {
        await navigator.share({ files: [file] })
        return
      } catch (error) {
        if (error instanceof DOMException && error.name === 'AbortError') return
      }
    }
  }

  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
  // Safari su iPhone annulla il download se l'URL viene revocato subito.
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000)
}

export function PdfDownloadButton({
  url,
  children,
  ...buttonProps
}: Omit<ComponentProps<typeof Button>, 'asChild' | 'onClick'> & { url: string }) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState<PdfStyle | null>(null)

  async function download(style: PdfStyle) {
    setBusy(style)
    try {
      await downloadPdf(url, style)
      setOpen(false)
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : 'Download non riuscito.')
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <Button {...buttonProps} onClick={() => setOpen(true)}>
        <FileDown aria-hidden="true" />
        {children}
      </Button>
      <Dialog onOpenChange={setOpen} open={open}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Quale versione vuoi scaricare?</DialogTitle>
            <DialogDescription>
              Il contenuto è lo stesso, cambia solo la grafica.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-3 sm:grid-cols-2">
            {STYLES.map((style) => (
              <button
                className="flex items-center gap-3 rounded-xl border p-4 text-left transition outline-none hover:border-primary hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 sm:flex-col sm:items-start"
                disabled={busy !== null}
                key={style.value}
                onClick={() => void download(style.value)}
                type="button"
              >
                <span
                  aria-hidden="true"
                  className={`h-12 w-9 shrink-0 rounded-md border-2 border-foreground/40 ${style.swatch}`}
                />
                <span>
                  <span className="block font-semibold">
                    {busy === style.value ? 'Scarico…' : style.label}
                  </span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">
                    {style.hint}
                  </span>
                </span>
              </button>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </>
  )
}
