import { Check, Lock, Save, Star } from 'lucide-react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { type Ballot, type BallotSubmit } from '@/lib/site-user'
import { useBallotAction } from '@/lib/site-user-hooks'
import { cn } from '@/lib/utils'

const textareaClass =
  'min-h-20 w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30'

// "Il mio voto": strumenti dichiarati, massimo di brani e commento generale.
export function MyVoteCard({ ballot, votingOpen }: { ballot: Ballot; votingOpen: boolean }) {
  const action = useBallotAction(ballot.confettura_id)
  const locked = useMemo(() => new Set(ballot.declared_families), [ballot.declared_families])
  const [families, setFamilies] = useState<Set<string>>(() => new Set(ballot.declared_families))
  const [other, setOther] = useState('')
  const [maxSongs, setMaxSongs] = useState(ballot.max_songs ? String(ballot.max_songs) : '')
  const [comment, setComment] = useState('')

  const parsedMax = Number.parseInt(maxSongs, 10)
  const maxValue = Number.isFinite(parsedMax) && parsedMax >= 1 ? Math.min(parsedMax, 100) : null
  const maxChanged = maxValue !== (ballot.max_songs ?? null)
  const newFamilies = [...families].filter((family) => !locked.has(family))
  const dirty =
    newFamilies.length > 0 ||
    other.trim() !== '' ||
    maxChanged ||
    (comment.trim() !== '' && !ballot.general_comment)

  function save() {
    const payload: BallotSubmit = {
      declared_families: [...families],
      declared_other: other.trim(),
      general_comment: ballot.general_comment ? '' : comment.trim(),
    }
    if (maxChanged) payload.max_songs = maxValue
    action.mutate(payload, {
      onSuccess: () => {
        setOther('')
        setComment('')
        toast.success('Il tuo voto è aggiornato.')
      },
    })
  }

  return (
    <details className="group mt-6 rounded-xl border bg-background p-5" open={!ballot.declared_families.length}>
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-semibold">
        Il mio voto
        <span className="text-xs font-normal text-muted-foreground group-open:hidden">
          {ballot.declared_families.length
            ? `Suoni: ${ballot.declared_families.join(', ')}`
            : 'Strumenti, massimo brani, commento'}
          {ballot.max_songs ? ` · max ${ballot.max_songs} brani` : ''}
        </span>
      </summary>
      <div className="mt-4 space-y-5">
        <div>
          <p className="text-sm font-medium">Cosa suoni?</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {ballot.families.map((family) => {
              const active = families.has(family)
              const isLocked = locked.has(family)
              return (
                <button
                  aria-pressed={active}
                  className={cn(
                    'inline-flex min-h-8 items-center gap-1.5 rounded-full border px-3 py-1 text-sm transition',
                    active
                      ? 'border-primary bg-primary text-primary-foreground'
                      : 'bg-background hover:border-primary/60 hover:bg-muted',
                    isLocked && 'cursor-not-allowed opacity-80',
                  )}
                  disabled={isLocked || !votingOpen}
                  key={family}
                  onClick={() =>
                    setFamilies((current) => {
                      const next = new Set(current)
                      if (next.has(family)) next.delete(family)
                      else next.add(family)
                      return next
                    })
                  }
                  title={isLocked ? 'Già inviato: non si può togliere' : undefined}
                  type="button"
                >
                  {isLocked ? <Lock className="size-3" /> : active ? <Check className="size-3" /> : null}
                  {family}
                </button>
              )
            })}
          </div>
          {ballot.declared_other ? (
            <p className="mt-2 text-sm text-muted-foreground">Altro: {ballot.declared_other}</p>
          ) : null}
          {votingOpen ? (
            <Input
              aria-label="Altro strumento"
              className="mt-2"
              maxLength={500}
              onChange={(event) => setOther(event.target.value)}
              placeholder="Altro (es. armonica)…"
              value={other}
            />
          ) : null}
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <div className="space-y-1.5">
            <Label htmlFor="my-max-songs">Quanti brani al massimo?</Label>
            <Input
              className="w-24"
              disabled={!votingOpen}
              id="my-max-songs"
              inputMode="numeric"
              max={100}
              min={1}
              onChange={(event) => setMaxSongs(event.target.value)}
              placeholder="—"
              type="number"
              value={maxSongs}
            />
          </div>
          <p className="pb-2 text-xs text-muted-foreground">
            Facoltativo. Oltre questo numero passi dietro agli altri, ma non vieni escluso.
          </p>
        </div>
        <div className="space-y-1.5">
          <p className="text-sm font-medium">Commento generale</p>
          {ballot.general_comment ? (
            <p className="text-sm text-muted-foreground">{ballot.general_comment}</p>
          ) : (
            <textarea
              aria-label="Commento generale"
              className={textareaClass}
              disabled={!votingOpen}
              maxLength={5000}
              onChange={(event) => setComment(event.target.value)}
              placeholder="Dubbi, disponibilità, richieste…"
              value={comment}
            />
          )}
        </div>
        {votingOpen ? (
          <Button disabled={!dirty || action.isPending} onClick={save}>
            <Save />
            {action.isPending ? 'Salvo…' : 'Salva'}
          </Button>
        ) : null}
      </div>
    </details>
  )
}

// Nota personale su un brano: una sola, poi non si modifica (06 F1).
export function NoteDialog({
  confetturaId,
  song,
  onClose,
}: {
  confetturaId: number
  song: { id: number; title: string } | null
  onClose: () => void
}) {
  const action = useBallotAction(confetturaId)
  const [text, setText] = useState('')
  return (
    <Dialog
      onOpenChange={(open) => {
        if (!open) {
          setText('')
          onClose()
        }
      }}
      open={song !== null}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Nota su «{song?.title}»</DialogTitle>
          <DialogDescription>
            La legge l’organizzazione. Dopo l’invio non si può modificare.
          </DialogDescription>
        </DialogHeader>
        <textarea
          aria-label="Testo della nota"
          autoFocus
          className={textareaClass}
          maxLength={2000}
          onChange={(event) => setText(event.target.value)}
          placeholder="Es. tonalità, con chi vorresti suonarlo…"
          value={text}
        />
        <div className="flex justify-end gap-2">
          <Button onClick={onClose} variant="outline">
            Annulla
          </Button>
          <Button
            disabled={!text.trim() || action.isPending || song === null}
            onClick={() =>
              song &&
              action.mutate(
                { notes: [{ song_id: song.id, text: text.trim() }] },
                {
                  onSuccess: () => {
                    toast.success('Nota inviata.')
                    setText('')
                    onClose()
                  },
                },
              )
            }
          >
            {action.isPending ? 'Invio…' : 'Invia nota'}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

export function FavoriteStar({
  active,
  locked,
  disabledReason,
  onClick,
}: {
  active: boolean
  locked: boolean
  disabledReason: string | null
  onClick: () => void
}) {
  const disabled = locked || (!active && disabledReason !== null)
  return (
    <button
      aria-label="Ci tengo"
      aria-pressed={active}
      className={cn(
        'inline-flex h-7 items-center gap-1 rounded-full border px-2.5 text-xs font-medium transition',
        active
          ? 'border-amber-500/60 bg-amber-500/15 text-amber-800 dark:text-amber-200'
          : 'text-muted-foreground hover:border-amber-500/60 hover:text-foreground',
        disabled && 'cursor-not-allowed',
        disabled && !active && 'opacity-50',
      )}
      disabled={disabled}
      onClick={onClick}
      title={locked ? 'Già inviato: non si può togliere' : (disabledReason ?? 'Segna «Ci tengo»')}
      type="button"
    >
      <Star className={cn('size-3.5', active && 'fill-current')} />
      Ci tengo
    </button>
  )
}
