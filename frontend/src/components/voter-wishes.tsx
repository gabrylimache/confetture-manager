import { MessageSquareText, Star } from 'lucide-react'
import type { components } from '@/lib/api-types'

type Fan = components['schemas']['WorkspaceFanRead']
type VoterNote = components['schemas']['WorkspaceVoterNoteRead']

export function FavoriteMark() {
  return (
    <Star
      aria-label="Ci tiene"
      className="size-3.5 shrink-0 fill-amber-500 text-amber-500"
      role="img"
    />
  )
}

// «Ci tengo» e note lasciate da chi ha votato un brano: li vede solo l'admin.
export function VoterWishes({ fans, notes }: { fans: Fan[]; notes: VoterNote[] }) {
  if (fans.length === 0 && notes.length === 0) return null
  return (
    <div className="space-y-2 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3 text-sm">
      {fans.length > 0 ? (
        <p className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
          <FavoriteMark />
          <span className="font-medium">Ci tengono:</span>
          <span className="wrap-anywhere">{fans.map((fan) => fan.musician_name).join(', ')}</span>
        </p>
      ) : null}
      {notes.map((note) => (
        <p className="flex items-start gap-1.5" key={note.musician_id}>
          <MessageSquareText
            aria-hidden="true"
            className="mt-0.5 size-3.5 shrink-0 text-muted-foreground"
          />
          <span className="min-w-0 whitespace-pre-line wrap-anywhere">
            <span className="font-medium">{note.musician_name}:</span> {note.text}
          </span>
        </p>
      ))}
    </div>
  )
}
