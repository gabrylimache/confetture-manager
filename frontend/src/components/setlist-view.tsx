import { FileDown } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import {
  type PublicSlot,
  type PublicSong,
  filterSongs,
  musicianNames,
} from '@/lib/public-setlist'
import { cn } from '@/lib/utils'

export type SetlistData = {
  confettura_name: string
  event_date: string
  snapshot_kind: 'official' | 'provisional'
  published_at: string
  songs: PublicSong[]
}

type SetlistViewProps = {
  data: SetlistData
  generalPdfUrl: string | null
  personalPdfUrl: (musician: string) => string | undefined
  initialMusician?: string
}

function formatEventDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString('it-IT', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

function SlotRow({ slot }: { slot: PublicSlot }) {
  const tentative = slot.status === 'tentative' && slot.musician
  return (
    <li className="flex items-baseline justify-between gap-4 border-t py-2 first:border-t-0">
      <span className="text-sm text-muted-foreground">{slot.display_name}</span>
      <span
        aria-label={tentative ? `${slot.musician}, provvisorio` : undefined}
        className={cn(
          'text-right text-sm',
          slot.status === 'locked' && 'font-semibold',
          slot.status === 'tentative' && 'italic',
          !slot.musician && 'text-muted-foreground',
        )}
      >
        {slot.musician ?? 'Da assegnare'}
        {tentative ? '*' : ''}
      </span>
    </li>
  )
}

// Scaletta in sola lettura (vecchio sito confetture-pubblico, 06 §3).
export function SetlistView({
  data,
  generalPdfUrl,
  personalPdfUrl,
  initialMusician = '',
}: SetlistViewProps) {
  const names = useMemo(() => musicianNames(data), [data])
  const [musician, setMusician] = useState(
    names.includes(initialMusician) ? initialMusician : '',
  )
  const songs = useMemo(() => filterSongs(data, musician), [data, musician])
  const personalPdf = musician ? personalPdfUrl(musician) : undefined
  const isOfficial = data.snapshot_kind === 'official'

  return (
    <>
      <p className="text-sm font-medium text-muted-foreground">SCALETTA</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
        {data.confettura_name}
      </h1>
      <p className="mt-3 text-muted-foreground">
        {formatEventDate(data.event_date)}
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
        <Badge variant={isOfficial ? 'default' : 'secondary'}>
          {isOfficial ? 'Ufficiale' : 'Provvisoria'}
        </Badge>
        <time dateTime={data.published_at}>
          Pubblicata il {new Date(data.published_at).toLocaleString('it-IT')}
        </time>
      </div>

      <div className="mt-8 flex flex-col gap-3 rounded-xl border bg-background p-4 sm:flex-row sm:items-end">
        <div className="flex flex-1 flex-col gap-2">
          <Label htmlFor="musician-filter">Filtra per musicista</Label>
          <select
            className="h-9 rounded-md border border-input bg-transparent px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-50 dark:bg-input/30"
            id="musician-filter"
            onChange={(event) => setMusician(event.target.value)}
            value={musician}
          >
            <option value="">Tutti i musicisti</option>
            {names.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </div>
        {generalPdfUrl ? (
          <Button asChild variant="default">
            <a href={generalPdfUrl} rel="noreferrer" target="_blank">
              <FileDown />
              PDF generale
            </a>
          </Button>
        ) : null}
        {personalPdf ? (
          <Button asChild variant="outline">
            <a href={personalPdf} rel="noreferrer" target="_blank">
              <FileDown />
              PDF personale
            </a>
          </Button>
        ) : null}
      </div>

      <div className="mt-8 grid gap-4">
        {songs.length === 0 ? (
          <p className="text-muted-foreground">
            Nessun brano per il filtro selezionato.
          </p>
        ) : (
          songs.map((song) => (
            <Card key={song.position}>
              <CardHeader className="flex flex-row items-baseline justify-between gap-4">
                <CardTitle className="text-lg">
                  {song.position}. {song.title}
                </CardTitle>
                {song.tonality ? (
                  <Badge variant="outline">{song.tonality}</Badge>
                ) : null}
              </CardHeader>
              <CardContent>
                {song.public_notes ? (
                  <p className="mb-3 text-sm text-muted-foreground">
                    {song.public_notes}
                  </p>
                ) : null}
                <ul>
                  {song.slots.map((slot, index) => (
                    <SlotRow key={`${slot.display_name}-${index}`} slot={slot} />
                  ))}
                </ul>
              </CardContent>
            </Card>
          ))
        )}
      </div>

      <footer className="mt-10 border-t pt-6 text-sm text-muted-foreground">
        Stato assegnazioni: <strong className="text-foreground">assegnato</strong>
        , <em>provvisorio*</em>, da assegnare.
      </footer>
    </>
  )
}
