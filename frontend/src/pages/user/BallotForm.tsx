import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Check,
  ExternalLink,
  Lightbulb,
  ListMusic,
  Lock,
  MessageSquarePlus,
  Pencil,
  Send,
  Star,
  StickyNote,
  Trash2,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import {
  DeleteProposalDialog,
  type EditableProposal,
  SongProposalDialog,
} from '@/components/song-proposal-dialog'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ApiError } from '@/lib/api'
import { type Ballot, ballotKey, overviewKey, submitBallot } from '@/lib/site-user'
import { cn } from '@/lib/utils'

const textareaClass =
  'min-h-20 w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30'

function ToggleChip({
  active,
  locked,
  label,
  onClick,
}: {
  active: boolean
  locked?: boolean
  label: string
  onClick: () => void
}) {
  return (
    <button
      aria-pressed={active}
      className={cn(
        'inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-sm transition',
        active
          ? 'border-primary bg-primary text-primary-foreground'
          : 'bg-background hover:border-primary/60 hover:bg-muted',
        locked && 'cursor-not-allowed opacity-80',
      )}
      disabled={locked}
      onClick={onClick}
      title={locked ? 'Già inviato: non si può togliere' : undefined}
      type="button"
    >
      {locked ? <Lock className="size-3.5" /> : active ? <Check className="size-3.5" /> : null}
      {label}
    </button>
  )
}

function FavoriteButton({
  active,
  locked,
  disabled,
  reason,
  onClick,
}: {
  active: boolean
  locked: boolean
  disabled: boolean
  reason: string
  onClick: () => void
}) {
  return (
    <button
      aria-label="Ci tengo"
      aria-pressed={active}
      className={cn(
        'inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium transition',
        active
          ? 'border-amber-500/60 bg-amber-500/15 text-amber-800 dark:text-amber-200'
          : 'text-muted-foreground hover:border-amber-500/60 hover:text-foreground',
        (locked || (disabled && !active)) && 'cursor-not-allowed',
        disabled && !active && 'opacity-50',
      )}
      disabled={locked || (disabled && !active)}
      onClick={onClick}
      title={locked ? 'Già inviato: non si può togliere' : disabled && !active ? reason : undefined}
      type="button"
    >
      {locked ? <Lock className="size-3" /> : <Star className={cn('size-3.5', active && 'fill-current')} />}
      Ci tengo
    </button>
  )
}

// Form di voto interno (docs/06-area-utenti.md §10). Le scelte già inviate
// sono bloccate: si può solo aggiungere (F1).
export function BallotForm({
  ballot,
  onDone,
}: {
  ballot: Ballot
  onDone?: () => void
}) {
  const queryClient = useQueryClient()
  const lockedFamilies = useMemo(
    () => new Set(ballot.declared_families),
    [ballot.declared_families],
  )
  const lockedSlots = useMemo(
    () =>
      new Set(
        ballot.songs.flatMap((song) =>
          song.slots.filter((slot) => slot.selected).map((slot) => slot.id),
        ),
      ),
    [ballot.songs],
  )
  const [families, setFamilies] = useState<Set<string>>(
    () => new Set(ballot.declared_families),
  )
  const [other, setOther] = useState('')
  const [slots, setSlots] = useState<Set<number>>(() => new Set())
  const [notes, setNotes] = useState<Record<number, string>>({})
  const [openNotes, setOpenNotes] = useState<Set<number>>(() => new Set())
  const [comment, setComment] = useState('')
  const lockedFavorites = useMemo(
    () => new Set(ballot.songs.filter((song) => song.favorite).map((song) => song.id)),
    [ballot.songs],
  )
  const [favorites, setFavorites] = useState<Set<number>>(() => new Set())
  const [maxSongs, setMaxSongs] = useState(ballot.max_songs ? String(ballot.max_songs) : '')
  const [onlyMine, setOnlyMine] = useState(true)
  const [proposalOpen, setProposalOpen] = useState(false)
  const [editing, setEditing] = useState<EditableProposal | null>(null)
  const [deleting, setDeleting] = useState<{ id: number; title: string } | null>(null)
  const [confirming, setConfirming] = useState(false)

  const filterActive = onlyMine && families.size > 0
  const visibleSongs = ballot.songs.filter(
    (song) =>
      !filterActive ||
      song.is_mine ||
      song.slots.length === 0 ||
      song.slots.some(
        (slot) => families.has(slot.family) || lockedSlots.has(slot.id) || slots.has(slot.id),
      ),
  )
  const allSelected = new Set([...lockedSlots, ...slots])
  const songsWithChoice = ballot.songs.filter((song) =>
    song.slots.some((slot) => allSelected.has(slot.id)),
  ).length
  const newNotes = Object.entries(notes).filter(([, text]) => text.trim())
  // «Ci tengo» vale solo sui brani dove è scelto almeno uno strumento.
  const songHasChoice = (songId: number) =>
    ballot.songs.some(
      (song) => song.id === songId && song.slots.some((slot) => allSelected.has(slot.id)),
    )
  const newFavorites = [...favorites].filter(
    (songId) => !lockedFavorites.has(songId) && songHasChoice(songId),
  )
  const favoritesUsed = lockedFavorites.size + newFavorites.length
  const parsedMax = Number.parseInt(maxSongs, 10)
  const maxValue = Number.isFinite(parsedMax) && parsedMax >= 1 ? Math.min(parsedMax, 100) : null
  const maxChanged = maxValue !== (ballot.max_songs ?? null)
  const newFamilies = [...families].filter((family) => !lockedFamilies.has(family))
  const hasNewContent =
    !ballot.has_voted ||
    slots.size > 0 ||
    newNotes.length > 0 ||
    newFamilies.length > 0 ||
    newFavorites.length > 0 ||
    maxChanged ||
    other.trim() !== '' ||
    (comment.trim() !== '' && !ballot.general_comment)

  const submit = useMutation({
    mutationFn: () =>
      submitBallot(ballot.confettura_id, {
        declared_families: [...families],
        declared_other: other.trim(),
        general_comment: ballot.general_comment ? '' : comment.trim(),
        slot_ids: [...slots],
        notes: newNotes.map(([songId, text]) => ({
          song_id: Number(songId),
          text: text.trim(),
        })),
        favorite_song_ids: newFavorites,
        max_songs: maxValue,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(ballotKey(ballot.confettura_id), updated)
      void queryClient.invalidateQueries({ queryKey: overviewKey(ballot.confettura_id) })
      setConfirming(false)
      toast.success(ballot.has_voted ? 'Scelte aggiunte.' : 'Voto inviato. Grazie!')
      onDone?.()
    },
    onError: (error) => {
      toast.error(error instanceof ApiError ? error.message : 'Invio non riuscito.')
    },
  })

  function toggle<T>(set: Set<T>, value: T): Set<T> {
    const next = new Set(set)
    if (next.has(value)) next.delete(value)
    else next.add(value)
    return next
  }

  const summary = ballot.songs
    .map((song) => ({
      id: song.id,
      title: song.title,
      slots: song.slots.filter((slot) => slots.has(slot.id)).map((slot) => slot.display_name),
      note: notes[song.id]?.trim() ?? '',
      favorite: newFavorites.includes(song.id),
    }))
    .filter((item) => item.slots.length > 0 || item.note || item.favorite)
  const summarySlots = summary.reduce((total, item) => total + item.slots.length, 0)
  const summarySongs = summary.filter((item) => item.slots.length > 0).length
  const summaryNotes = summary.filter((item) => item.note).length
  const extraInfo = [
    newFamilies.length ? `Suoni: ${newFamilies.join(', ')}` : '',
    other.trim() ? `Altro: ${other.trim()}` : '',
    maxChanged
      ? maxValue
        ? `Massimo ${maxValue} ${maxValue === 1 ? 'brano' : 'brani'}`
        : 'Nessun massimo di brani'
      : '',
    comment.trim() && !ballot.general_comment ? 'Commento generale' : '',
  ].filter(Boolean)

  return (
    <div className="pb-28">
      <section className="rounded-xl border bg-background p-5">
        <h2 className="font-semibold">1. Cosa suoni?</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Serve per mostrarti per primi i brani che ti riguardano.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          {ballot.families.map((family) => (
            <ToggleChip
              active={families.has(family)}
              key={family}
              label={family}
              locked={lockedFamilies.has(family)}
              onClick={() => setFamilies((current) => toggle(current, family))}
            />
          ))}
        </div>
        <div className="mt-4 space-y-2">
          <Label htmlFor="ballot-other">Altro (facoltativo)</Label>
          {ballot.declared_other ? (
            <p className="text-sm text-muted-foreground">
              Già indicato: {ballot.declared_other}
            </p>
          ) : null}
          <Input
            id="ballot-other"
            maxLength={500}
            onChange={(event) => setOther(event.target.value)}
            placeholder="Es. armonica, theremin…"
            value={other}
          />
        </div>
      </section>

      <section className="mt-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">2. Brani</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Con <Star className="inline size-3.5 -translate-y-px" /> <strong>Ci tengo</strong>{' '}
              segnali fino a {ballot.max_favorites} brani a cui tieni di più: a parità di
              condizioni passi avanti.{' '}
              <span className="font-medium text-foreground tabular-nums">
                {favoritesUsed}/{ballot.max_favorites}
              </span>
            </p>
          </div>
          <Button onClick={() => setProposalOpen(true)} size="sm" variant="outline">
            <Lightbulb />
            Proponi una canzone
          </Button>
          <label className="flex items-center gap-2 text-sm">
            <input
              checked={onlyMine}
              className="size-4 accent-primary"
              disabled={families.size === 0}
              onChange={(event) => setOnlyMine(event.target.checked)}
              type="checkbox"
            />
            Mostra solo i brani con i miei strumenti
            <span className="text-muted-foreground">
              ({visibleSongs.length} su {ballot.songs.length})
            </span>
          </label>
        </div>
        <div className="mt-4 grid gap-4">
          {visibleSongs.map((song) => {
            const noteOpen = openNotes.has(song.id) || Boolean(notes[song.id])
            return (
              <Card
                className={cn(song.is_proposal && 'border-dashed border-sky-500/60')}
                key={song.id}
              >
                <CardHeader className="flex flex-row items-center justify-between gap-3">
                  <div className="min-w-0">
                    <CardTitle className="text-lg">{song.title}</CardTitle>
                    {song.is_proposal ? (
                      <p className="mt-1 flex flex-wrap items-center gap-2 text-xs">
                        <span className="inline-flex items-center gap-1 rounded-full bg-sky-500/15 px-2 py-0.5 font-medium text-sky-700 dark:text-sky-300">
                          <Lightbulb className="size-3" />
                          Proposta
                        </span>
                        <span className="text-muted-foreground">
                          di {song.is_mine ? 'te' : song.proposed_by}
                        </span>
                        {song.is_mine ? (
                          <>
                            <Button
                              onClick={() =>
                                setEditing({
                                  id: song.id,
                                  title: song.title,
                                  link: song.link,
                                  public_notes: song.public_notes,
                                  slots: song.slots,
                                })
                              }
                              size="xs"
                              variant="outline"
                            >
                              <Pencil />
                              Modifica
                            </Button>
                            <Button
                              className="text-destructive"
                              onClick={() => setDeleting({ id: song.id, title: song.title })}
                              size="xs"
                              variant="ghost"
                            >
                              <Trash2 />
                              Ritira
                            </Button>
                          </>
                        ) : null}
                      </p>
                    ) : null}
                    {song.link || song.public_notes ? (
                      <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                        {song.link ? (
                          <a
                            className="inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline"
                            href={song.link}
                            rel="noreferrer"
                            target="_blank"
                          >
                            <ExternalLink className="size-3.5" />
                            Ascolta
                          </a>
                        ) : null}
                        {song.public_notes}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {song.tonality ? <Badge variant="outline">{song.tonality}</Badge> : null}
                    <FavoriteButton
                      active={lockedFavorites.has(song.id) || newFavorites.includes(song.id)}
                      disabled={
                        !songHasChoice(song.id) ||
                        (favoritesUsed >= ballot.max_favorites &&
                          !newFavorites.includes(song.id))
                      }
                      locked={lockedFavorites.has(song.id)}
                      onClick={() => setFavorites((current) => toggle(current, song.id))}
                      reason={
                        !songHasChoice(song.id)
                          ? 'Scegli prima uno strumento in questo brano'
                          : `Hai già usato tutti i ${ballot.max_favorites} «Ci tengo»`
                      }
                    />
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex flex-wrap gap-2">
                    {song.slots.map((slot) => (
                      <ToggleChip
                        active={allSelected.has(slot.id)}
                        key={slot.id}
                        label={slot.display_name}
                        locked={lockedSlots.has(slot.id)}
                        onClick={() => setSlots((current) => toggle(current, slot.id))}
                      />
                    ))}
                  </div>
                  {song.note ? (
                    <p className="text-sm text-muted-foreground">
                      La tua nota: {song.note}
                    </p>
                  ) : noteOpen ? (
                    <textarea
                      aria-label={`Nota per ${song.title}`}
                      className={textareaClass}
                      maxLength={2000}
                      onChange={(event) =>
                        setNotes((current) => ({ ...current, [song.id]: event.target.value }))
                      }
                      placeholder="Es. tonalità, con chi vorresti suonarlo…"
                      value={notes[song.id] ?? ''}
                    />
                  ) : (
                    <button
                      className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
                      onClick={() => setOpenNotes((current) => toggle(current, song.id))}
                      type="button"
                    >
                      <MessageSquarePlus className="size-4" />
                      Aggiungi una nota
                    </button>
                  )}
                </CardContent>
              </Card>
            )
          })}
          {visibleSongs.length === 0 ? (
            <p className="text-muted-foreground">
              Nessun brano con i tuoi strumenti. Togli il filtro per vederli tutti.
            </p>
          ) : null}
        </div>
      </section>

      <section className="mt-6 rounded-xl border bg-background p-5">
        <h2 className="font-semibold">3. Quanti brani vorresti suonare al massimo? (facoltativo)</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Oltre questo numero, nelle scelte passi dietro agli altri candidati, ma non vieni
          escluso. Puoi cambiarlo finché le votazioni sono aperte.
        </p>
        <div className="mt-3 flex items-center gap-3">
          <Input
            aria-label="Massimo di brani"
            className="w-24"
            inputMode="numeric"
            max={100}
            min={1}
            onChange={(event) => setMaxSongs(event.target.value)}
            placeholder="—"
            type="number"
            value={maxSongs}
          />
          <span className="text-sm text-muted-foreground">
            {maxValue ? (maxValue === 1 ? 'brano' : 'brani') : 'nessun limite'}
          </span>
        </div>
      </section>

      <section className="mt-6 rounded-xl border bg-background p-5">
        <h2 className="font-semibold">4. Commento generale (facoltativo)</h2>
        {ballot.general_comment ? (
          <p className="mt-3 text-sm text-muted-foreground">{ballot.general_comment}</p>
        ) : (
          <textarea
            aria-label="Commento generale"
            className={cn(textareaClass, 'mt-3')}
            maxLength={5000}
            onChange={(event) => setComment(event.target.value)}
            placeholder="Dubbi, disponibilità, richieste…"
            value={comment}
          />
        )}
      </section>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t bg-background/95 backdrop-blur">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-5 py-3 sm:px-8">
          <p className="text-sm">
            Hai scelto <strong>{allSelected.size}</strong>{' '}
            {allSelected.size === 1 ? 'strumento' : 'strumenti'} in{' '}
            <strong>{songsWithChoice}</strong> {songsWithChoice === 1 ? 'brano' : 'brani'}
          </p>
          <Button disabled={!hasNewContent || submit.isPending} onClick={() => setConfirming(true)}>
            {ballot.has_voted ? 'Aggiungi al voto' : 'Invia voto'}
          </Button>
        </div>
      </div>

      <SongProposalDialog
        confetturaId={ballot.confettura_id}
        onClose={() => {
          setProposalOpen(false)
          setEditing(null)
        }}
        open={proposalOpen || editing !== null}
        proposal={editing}
      />
      <DeleteProposalDialog
        confetturaId={ballot.confettura_id}
        onClose={() => setDeleting(null)}
        proposal={deleting}
      />

      <Dialog onOpenChange={setConfirming} open={confirming}>
        <DialogContent className="gap-0 overflow-hidden p-0 sm:max-w-lg">
          <DialogHeader className="border-b bg-muted/40 px-6 pt-6 pb-5 text-left">
            <div className="flex items-center gap-3">
              <div className="grid size-10 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground">
                <Send className="size-4" />
              </div>
              <div>
                <DialogTitle className="text-lg">
                  {ballot.has_voted ? 'Aggiungi al tuo voto' : 'Riepilogo del voto'}
                </DialogTitle>
                <DialogDescription>Controlla le tue scelte prima di inviarle.</DialogDescription>
              </div>
            </div>
            <div className="mt-5 grid grid-cols-3 gap-2">
              {[
                { label: summarySlots === 1 ? 'strumento' : 'strumenti', value: summarySlots },
                { label: summarySongs === 1 ? 'brano' : 'brani', value: summarySongs },
                { label: summaryNotes === 1 ? 'nota' : 'note', value: summaryNotes },
              ].map((item) => (
                <div className="rounded-lg border bg-background px-3 py-2 text-center" key={item.label}>
                  <p className="text-xl font-semibold tabular-nums">{item.value}</p>
                  <p className="text-xs text-muted-foreground">{item.label}</p>
                </div>
              ))}
            </div>
          </DialogHeader>

          <div className="max-h-[45vh] overflow-y-auto px-6 py-4">
            {summary.length ? (
              <ul className="space-y-3">
                {summary.map((item) => (
                  <li className="rounded-lg border p-3" key={item.id}>
                    <p className="flex items-center gap-2 text-sm font-medium">
                      <ListMusic className="size-4 text-muted-foreground" />
                      {item.title}
                      {item.favorite ? (
                        <span className="ml-auto inline-flex items-center gap-1 text-xs font-normal text-amber-700 dark:text-amber-300">
                          <Star className="size-3.5 fill-current" />
                          Ci tengo
                        </span>
                      ) : null}
                    </p>
                    {item.slots.length ? (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {item.slots.map((slot) => (
                          <span
                            className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2.5 py-0.5 text-xs font-medium text-foreground"
                            key={slot}
                          >
                            <Check className="size-3" />
                            {slot}
                          </span>
                        ))}
                      </div>
                    ) : null}
                    {item.note ? (
                      <p className="mt-2 flex items-start gap-1.5 text-xs text-muted-foreground italic">
                        <StickyNote className="mt-0.5 size-3.5 shrink-0" />
                        {item.note}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : (
              <div className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
                {ballot.has_voted
                  ? 'Nessun nuovo strumento: invii solo le altre informazioni.'
                  : 'Non hai scelto nessuno strumento. Risulterai comunque tra chi ha votato.'}
              </div>
            )}
            {extraInfo.length ? (
              <p className="mt-4 text-xs text-muted-foreground">
                Invii anche: {extraInfo.join(' · ')}
              </p>
            ) : null}
          </div>

          <div className="border-t px-6 py-4">
            <p className="mb-4 flex items-center gap-2 text-xs text-muted-foreground">
              <Lock className="size-3.5 shrink-0" />
              Dopo l’invio potrai aggiungere altre scelte, ma non togliere queste.
            </p>
            <div className="flex flex-col-reverse gap-2 sm:flex-row">
              <Button className="sm:flex-1" onClick={() => setConfirming(false)} variant="outline">
                Torna al form
              </Button>
              <Button className="sm:flex-1" disabled={submit.isPending} onClick={() => submit.mutate()}>
                <Send className="size-4" />
                {submit.isPending ? 'Invio…' : ballot.has_voted ? 'Aggiungi' : 'Conferma e invia'}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
