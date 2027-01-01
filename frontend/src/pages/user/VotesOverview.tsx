import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Check,
  CircleAlert,
  CircleCheck,
  Clock,
  ExternalLink,
  Guitar,
  Lightbulb,
  ListMusic,
  MessageSquarePlus,
  Mic,
  Minus,
  Pencil,
  Plus,
  StickyNote,
  Trash2,
  Users,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import {
  DeleteProposalDialog,
  type EditableProposal,
  SongProposalDialog,
} from '@/components/song-proposal-dialog'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ApiError } from '@/lib/api'
import {
  type Ballot,
  type Overview,
  ballotKey,
  fetchOverview,
  overviewKey,
  submitBallot,
} from '@/lib/site-user'
import { useBallotAction } from '@/lib/site-user-hooks'
import { FavoriteStar, MyVoteCard, NoteDialog } from '@/pages/user/ScalettaParts'
import { useResetOnUnauthorized } from '@/lib/site-user-hooks'
import { cn } from '@/lib/utils'

type OverviewSong = Overview['songs'][number]
type Filter = 'all' | 'missing' | 'complete'

function songStats(song: OverviewSong) {
  const voices = new Set<string>()
  const players = new Set<string>()
  let missing = 0
  let mine = false
  for (const slot of song.slots) {
    for (const candidate of slot.candidates) {
      ;(slot.is_vocal ? voices : players).add(candidate.name)
      if (candidate.is_me) mine = true
    }
    if (slot.is_required && slot.candidates.length === 0) missing += 1
  }
  return { voices: voices.size, players: players.size, missing, mine }
}

type OverviewSlot = OverviewSong['slots'][number]
type CandidateStatus = OverviewSlot['candidates'][number]['status']

const statusStyle: Record<CandidateStatus, { chip: string; label: string }> = {
  confirmed: {
    chip: 'border-emerald-500/60 bg-emerald-500/15 text-emerald-800 dark:text-emerald-200',
    label: 'Confermato',
  },
  proposed: {
    chip: 'border-amber-500/60 bg-amber-500/15 text-amber-800 dark:text-amber-200',
    label: 'Proposto',
  },
  not_chosen: {
    chip: 'border-border bg-muted/40 text-muted-foreground line-through decoration-1',
    label: 'Non scelto',
  },
}

function StatusIcon({ status, className }: { status: CandidateStatus; className?: string }) {
  if (status === 'confirmed') return <Check className={className} />
  if (status === 'proposed') return <Clock className={className} />
  return <Minus className={className} />
}

function CandidateChip({
  candidate,
  slot,
  song,
}: {
  candidate: OverviewSlot['candidates'][number]
  slot: OverviewSlot
  song: string
}) {
  const status = candidate.status
  const chosen = slot.candidates.find((item) => item.status === 'confirmed')?.name
  const who = candidate.is_me ? 'Tu' : candidate.name
  const detail =
    status === 'confirmed'
      ? `${who} ${candidate.is_me ? 'sei confermato' : 'è confermato'} su ${slot.display_name}: il brano è chiuso.`
      : status === 'proposed'
        ? `${who} ${candidate.is_me ? 'ti sei proposto' : 'si è proposto'} per ${slot.display_name}. Finché il brano non è confermato c’è ancora spazio: proponiti anche tu.`
        : `Su ${slot.display_name} l’organizzazione ha scelto ${chosen}.`
  return (
    <span className="group relative inline-flex">
      <span
        aria-label={`${candidate.name}: ${statusStyle[status].label}`}
        className={cn(
          'inline-flex cursor-default items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring',
          statusStyle[status].chip,
          candidate.is_me && 'border-2 font-semibold shadow-sm',
        )}
        tabIndex={0}
      >
        <StatusIcon className="size-3" status={status} />
        {candidate.name}
        {candidate.is_me ? ' (tu)' : ''}
      </span>
      <span
        className="phone-tip pointer-events-none absolute bottom-full left-0 z-30 mb-2 w-60 sm:right-0 sm:left-auto rounded-lg border bg-popover p-3 text-left text-xs text-popover-foreground opacity-0 shadow-lg transition-opacity group-focus-within:opacity-100 group-hover:opacity-100"
        role="tooltip"
      >
        <span className="flex items-center gap-1.5 font-semibold">
          <StatusIcon className="size-3.5" status={status} />
          {statusStyle[status].label}
        </span>
        <span className="mt-1 block text-muted-foreground">
          {song} · {slot.display_name}
        </span>
        <span className="mt-1.5 block">{detail}</span>
      </span>
    </span>
  )
}

function Legend() {
  const items: { status: CandidateStatus; text: string }[] = [
    { status: 'proposed', text: 'Proposto: niente è deciso, puoi proporti anche tu' },
    { status: 'confirmed', text: 'Confermato: il brano è chiuso dall’organizzazione' },
    { status: 'not_chosen', text: 'Non scelto, in un brano già chiuso' },
  ]
  return (
    <details className="mt-5 rounded-xl border bg-background p-4">
      <summary className="cursor-pointer text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        Legenda
      </summary>
      <ul className="mt-3 grid gap-2.5 text-sm sm:grid-cols-2">
        {items.map((item) => (
          <li className="flex items-center gap-2.5" key={item.status}>
            <span
              className={cn(
                'inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs',
                statusStyle[item.status].chip,
              )}
            >
              <StatusIcon className="size-3" status={item.status} />
              Nome
            </span>
            <span className="text-muted-foreground">{item.text}</span>
          </li>
        ))}
        <li className="flex items-center gap-2.5">
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full border-2 border-amber-500/60 bg-amber-500/15 px-2.5 py-0.5 text-xs font-semibold text-amber-800 shadow-sm dark:text-amber-200">
            <Clock className="size-3" />
            Nome (tu)
          </span>
          <span className="text-muted-foreground">Sei tu: bordo spesso e “(tu)”</span>
        </li>
        <li className="flex items-center gap-2.5">
          <span className="inline-flex shrink-0 rounded-full border border-dashed border-amber-500/60 px-2.5 py-0.5 text-xs text-amber-700 dark:text-amber-300">
            Nessuno
          </span>
          <span className="text-muted-foreground">Strumento obbligatorio senza candidati</span>
        </li>
        <li className="flex items-center gap-2.5">
          <span className="grid size-6 shrink-0 place-items-center rounded-full border border-dashed border-primary/70 text-primary">
            <Plus className="size-3.5" />
          </span>
          <span className="text-muted-foreground">Proponiti su quello strumento</span>
        </li>
      </ul>
      <p className="mt-3 text-xs text-muted-foreground">
        Passa sopra un nome (o toccalo) per i dettagli.
      </p>
    </details>
  )
}

function StatTile({
  icon,
  label,
  value,
  tone,
}: {
  icon: React.ReactNode
  label: string
  value: string
  tone?: 'good' | 'warn'
}) {
  return (
    <div className="rounded-xl border bg-background p-4">
      <div
        className={cn(
          'flex items-center gap-2 text-xs font-medium text-muted-foreground',
          tone === 'good' && 'text-emerald-600 dark:text-emerald-400',
          tone === 'warn' && 'text-amber-600 dark:text-amber-400',
        )}
      >
        {icon}
        {label}
      </div>
      <p className="mt-2 text-2xl font-semibold tabular-nums">{value}</p>
    </div>
  )
}

// Scaletta in chiaro dopo il primo voto (06 §11.1): i voti di tutti e, finché
// le votazioni sono aperte, tutto quello che si faceva nel form.
export function VotesOverview({
  confetturaId,
  votingOpen,
  ballot,
}: {
  confetturaId: number
  votingOpen: boolean
  ballot: Ballot
}) {
  const queryClient = useQueryClient()
  const favoriteAction = useBallotAction(confetturaId)
  const [noteSong, setNoteSong] = useState<{ id: number; title: string } | null>(null)
  const [proposalOpen, setProposalOpen] = useState(false)
  const [editing, setEditing] = useState<EditableProposal | null>(null)
  const [deleting, setDeleting] = useState<{ id: number; title: string } | null>(null)
  const [favoriteTarget, setFavoriteTarget] = useState<{ id: number; title: string } | null>(
    null,
  )
  const ballotSongs = useMemo(
    () => new Map(ballot.songs.map((song) => [song.id, song])),
    [ballot.songs],
  )
  const favoritesUsed = ballot.songs.filter((song) => song.favorite).length
  const [pending, setPending] = useState<{ slotId: number; slot: string; song: string } | null>(
    null,
  )
  // Pulsante +: si aggiunge come proposta usando lo stesso invio del form,
  // che può solo aggiungere (06 F1) e rifiuta se le votazioni sono chiuse.
  const propose = useMutation({
    mutationFn: (slotId: number) =>
      submitBallot(confetturaId, {
        declared_other: '',
        general_comment: '',
        slot_ids: [slotId],
      }),
    onSuccess: (ballot) => {
      queryClient.setQueryData(ballotKey(confetturaId), ballot)
      void queryClient.invalidateQueries({ queryKey: overviewKey(confetturaId) })
      if (pending) toast.success(`Aggiunto come proposta: ${pending.slot} – ${pending.song}`)
      setPending(null)
    },
    onError: (error) => {
      toast.error(error instanceof ApiError ? error.message : 'Non è stato possibile aggiungerti.')
      setPending(null)
    },
  })
  const [filter, setFilter] = useState<Filter>('all')
  const [onlyMine, setOnlyMine] = useState(false)
  const overview = useQuery({
    queryKey: overviewKey(confetturaId),
    queryFn: () => fetchOverview(confetturaId),
    refetchOnWindowFocus: 'always',
  })
  useResetOnUnauthorized(overview.error)

  const songs = useMemo(
    () => (overview.data?.songs ?? []).map((song) => ({ song, stats: songStats(song) })),
    [overview.data],
  )

  if (overview.isPending) {
    return <p className="mt-10 text-muted-foreground">Caricamento del resoconto…</p>
  }
  if (overview.isError) {
    return (
      <p className="mt-10 text-muted-foreground">
        Impossibile caricare il resoconto. Riprova tra poco.
      </p>
    )
  }

  const complete = songs.filter(({ stats }) => stats.missing === 0).length
  const confirmedCount = songs.filter(({ song }) => song.confirmed).length
  const visible = songs.filter(
    ({ stats }) =>
      (filter === 'all' ||
        (filter === 'missing' ? stats.missing > 0 : stats.missing === 0)) &&
      (!onlyMine || stats.mine),
  )
  const filters: { key: Filter; label: string; count: number }[] = [
    { key: 'all', label: 'Tutti', count: songs.length },
    { key: 'missing', label: 'Mancano persone', count: songs.length - complete },
    { key: 'complete', label: 'Completi', count: complete },
  ]

  return (
    <section className="mt-10">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Scaletta</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            I voti di tutti, brano per brano.
            {votingOpen ? ' Puoi proporti, segnare «Ci tengo», aggiungere note e proporre canzoni.' : ''}
          </p>
        </div>
        {votingOpen ? (
          <Button onClick={() => setProposalOpen(true)} variant="outline">
            <Lightbulb />
            Proponi una canzone
          </Button>
        ) : null}
      </div>

      <MyVoteCard ballot={ballot} votingOpen={votingOpen} />

      <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3">
        <StatTile
          icon={<CircleCheck className="size-4" />}
          label="Brani confermati"
          tone="good"
          value={`${confirmedCount}/${songs.length}`}
        />
        <StatTile
          icon={<CircleAlert className="size-4" />}
          label="Mancano persone"
          tone={songs.length - complete > 0 ? 'warn' : undefined}
          value={String(songs.length - complete)}
        />
        <StatTile
          icon={<Users className="size-4" />}
          label="Hanno votato"
          value={String(overview.data.voters)}
        />
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border bg-background p-1">
          {filters.map((item) => (
            <button
              className={cn(
                'rounded-md px-3 py-1.5 text-sm transition',
                filter === item.key
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground',
              )}
              key={item.key}
              onClick={() => setFilter(item.key)}
              type="button"
            >
              {item.label} <span className="tabular-nums opacity-70">{item.count}</span>
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            checked={onlyMine}
            className="size-4 accent-primary"
            onChange={(event) => setOnlyMine(event.target.checked)}
            type="checkbox"
          />
          Solo i brani dove ci sono io
        </label>
      </div>

      <Legend />

      <div className="mt-5 grid gap-4">
        {visible.length === 0 ? (
          <p className="text-muted-foreground">Nessun brano per questo filtro.</p>
        ) : null}
        {visible.map(({ song, stats }) => (
          <Card
            className={cn(
              'overflow-visible',
              stats.mine && 'ring-1 ring-primary/40',
              song.is_proposal && 'border-dashed border-sky-500/60',
            )}
            key={song.id}
          >
            <CardHeader className="gap-2">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <CardTitle className="flex items-center gap-2 text-lg">
                    <ListMusic className="size-4 text-muted-foreground" />
                    {song.title}
                  </CardTitle>
                  {song.is_proposal ? (
                    <p className="mt-1 flex flex-wrap items-center gap-2 text-xs">
                      <span className="inline-flex items-center gap-1 rounded-full bg-sky-500/15 px-2 py-0.5 font-medium text-sky-700 dark:text-sky-300">
                        <Lightbulb className="size-3" />
                        Proposta
                      </span>
                      <span className="text-muted-foreground">
                        di {song.is_mine ? 'te' : song.proposed_by} · in attesa dell’organizzazione
                      </span>
                    </p>
                  ) : null}
                </div>
                {song.confirmed ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-1 text-xs font-medium text-emerald-700 dark:text-emerald-300">
                    <CircleCheck className="size-3.5" />
                    Confermato
                  </span>
                ) : stats.missing === 0 ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2.5 py-1 text-xs font-medium text-muted-foreground">
                    <Check className="size-3.5" />
                    Tutti gli strumenti hanno candidati
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-1 text-xs font-medium text-amber-700 dark:text-amber-300">
                    <CircleAlert className="size-3.5" />
                    {stats.missing === 1 ? 'Manca 1 strumento' : `Mancano ${stats.missing} strumenti`}
                  </span>
                )}
              </div>
              <p className="flex items-center gap-4 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <Mic className="size-3.5" />
                  {stats.voices} {stats.voices === 1 ? 'voce' : 'voci'}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Guitar className="size-3.5" />
                  {stats.players} {stats.players === 1 ? 'strumentista' : 'strumentisti'}
                </span>
              </p>
              {song.link || song.public_notes ? (
                <div className="space-y-1 text-sm">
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
                  {song.public_notes ? (
                    <p className="text-muted-foreground">{song.public_notes}</p>
                  ) : null}
                </div>
              ) : null}
              <SongActions
                ballotSong={ballotSongs.get(song.id)}
                favoritesUsed={favoritesUsed}
                maxFavorites={ballot.max_favorites}
                onDelete={() => setDeleting({ id: song.id, title: song.title })}
                onEdit={() => {
                  const own = ballotSongs.get(song.id)
                  if (own)
                    setEditing({
                      id: own.id,
                      title: own.title,
                      link: own.link,
                      public_notes: own.public_notes,
                      slots: own.slots,
                    })
                }}
                onFavorite={() => setFavoriteTarget({ id: song.id, title: song.title })}
                onNote={() => setNoteSong({ id: song.id, title: song.title })}
                pending={favoriteAction.isPending}
                song={song}
                votingOpen={votingOpen}
              />
            </CardHeader>
            <CardContent>
              <ul className="divide-y">
                {song.slots.map((slot) => (
                  <li
                    className="flex flex-col gap-2 py-2.5 sm:flex-row sm:items-center sm:justify-between"
                    key={slot.id}
                  >
                    <span className="text-sm text-muted-foreground">
                      {slot.display_name}
                      {!slot.is_required ? (
                        <span className="ml-1.5 text-xs opacity-70">(facoltativo)</span>
                      ) : null}
                    </span>
                    <span className="flex flex-wrap items-center gap-1.5 sm:justify-end">
                      {slot.candidates.length === 0 ? (
                        <span
                          className={cn(
                            'rounded-full px-2.5 py-0.5 text-xs',
                            slot.is_required
                              ? 'border border-dashed border-amber-500/60 text-amber-700 dark:text-amber-300'
                              : 'text-muted-foreground',
                          )}
                        >
                          {slot.is_required ? 'Nessuno' : '—'}
                        </span>
                      ) : (
                        slot.candidates.map((candidate) => (
                          <CandidateChip
                            candidate={candidate}
                            key={candidate.name}
                            slot={slot}
                            song={song.title}
                          />
                        ))
                      )}
                      {votingOpen && !slot.candidates.some((candidate) => candidate.is_me) ? (
                        <button
                          aria-label={`Aggiungiti come proposta: ${slot.display_name} – ${song.title}`}
                          className="grid size-6 place-items-center rounded-full border border-dashed border-primary/70 text-primary transition hover:bg-primary hover:text-primary-foreground"
                          onClick={() =>
                            setPending({ slotId: slot.id, slot: slot.display_name, song: song.title })
                          }
                          title="Aggiungiti come proposta"
                          type="button"
                        >
                          <Plus className="size-3.5" />
                        </button>
                      ) : null}
                    </span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        ))}
      </div>

      {overview.data.proposals.length > 0 ? (
        <section className="mt-10">
          <h3 className="font-semibold">Canzoni proposte</h3>
          <ul className="mt-3 divide-y rounded-xl border bg-background">
            {overview.data.proposals.map((item) => (
              <li className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-sm" key={item.id}>
                <span>
                  {item.title}
                  <span className="text-muted-foreground">
                    {' '}· di {item.is_mine ? 'te' : (item.proposed_by ?? '—')}
                  </span>
                </span>
                <span
                  className={cn(
                    'rounded-full px-2.5 py-0.5 text-xs font-medium',
                    item.status === 'accepted' &&
                      'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
                    item.status === 'rejected' && 'bg-muted text-muted-foreground line-through',
                    item.status === 'pending' && 'bg-sky-500/15 text-sky-700 dark:text-sky-300',
                  )}
                >
                  {item.status === 'accepted'
                    ? 'Accettata'
                    : item.status === 'rejected'
                      ? 'Rifiutata'
                      : 'In attesa'}
                </span>
                {item.rejection_reason ? (
                  <p className="w-full whitespace-pre-line wrap-anywhere text-muted-foreground">
                    <span className="font-medium text-foreground">Perché:</span>{' '}
                    {item.rejection_reason}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <SongProposalDialog
        confetturaId={confetturaId}
        onClose={() => {
          setProposalOpen(false)
          setEditing(null)
        }}
        open={proposalOpen || editing !== null}
        proposal={editing}
      />
      <DeleteProposalDialog
        confetturaId={confetturaId}
        onClose={() => setDeleting(null)}
        proposal={deleting}
      />
      <NoteDialog confetturaId={confetturaId} onClose={() => setNoteSong(null)} song={noteSong} />
      <AlertDialog
        onOpenChange={(open) => {
          if (!open && !favoriteAction.isPending) setFavoriteTarget(null)
        }}
        open={favoriteTarget !== null}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>«Ci tengo» su {favoriteTarget?.title}?</AlertDialogTitle>
            <AlertDialogDescription>
              Te ne restano {ballot.max_favorites - favoritesUsed} su {ballot.max_favorites}. A
              parità di condizioni passi avanti; dopo non si può togliere.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={favoriteAction.isPending}>Annulla</AlertDialogCancel>
            <AlertDialogAction
              disabled={favoriteAction.isPending}
              onClick={(event) => {
                event.preventDefault()
                if (!favoriteTarget) return
                favoriteAction.mutate(
                  { favorite_song_ids: [favoriteTarget.id] },
                  {
                    onSuccess: () => {
                      toast.success(`«Ci tengo» su ${favoriteTarget.title}.`)
                      setFavoriteTarget(null)
                    },
                  },
                )
              }}
            >
              Conferma
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog
        onOpenChange={(open) => {
          if (!open && !propose.isPending) setPending(null)
        }}
        open={pending !== null}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Aggiungerti come proposta?</AlertDialogTitle>
            <AlertDialogDescription>
              {pending ? (
                <>
                  <strong className="text-foreground">{pending.slot}</strong> in{' '}
                  <strong className="text-foreground">{pending.song}</strong>. Dopo non potrai
                  toglierti: la conferma spetta all’organizzazione.
                </>
              ) : null}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={propose.isPending}>Annulla</AlertDialogCancel>
            <AlertDialogAction
              disabled={propose.isPending}
              onClick={(event) => {
                event.preventDefault()
                if (pending) propose.mutate(pending.slotId)
              }}
            >
              {propose.isPending ? 'Aggiungo…' : 'Conferma'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}


type BallotSong = Ballot['songs'][number]

// Azioni personali su un brano: «Ci tengo», nota, e modifica/ritiro della propria proposta.
function SongActions({
  song,
  ballotSong,
  votingOpen,
  favoritesUsed,
  maxFavorites,
  pending,
  onFavorite,
  onNote,
  onEdit,
  onDelete,
}: {
  song: OverviewSong
  ballotSong: BallotSong | undefined
  votingOpen: boolean
  favoritesUsed: number
  maxFavorites: number
  pending: boolean
  onFavorite: () => void
  onNote: () => void
  onEdit: () => void
  onDelete: () => void
}) {
  if (!ballotSong) return null
  const plays = song.slots.some((slot) => slot.candidates.some((candidate) => candidate.is_me))
  const reason = !votingOpen
    ? 'Votazioni chiuse'
    : !plays
      ? 'Proponiti prima su uno strumento di questo brano'
      : favoritesUsed >= maxFavorites
        ? `Hai già usato tutti i ${maxFavorites} «Ci tengo»`
        : pending
          ? 'Attendi…'
          : null
  return (
    <div className="flex flex-wrap items-center gap-2">
      <FavoriteStar
        active={ballotSong.favorite}
        disabledReason={reason}
        locked={ballotSong.favorite}
        onClick={onFavorite}
      />
      {ballotSong.note ? (
        <span className="inline-flex items-center gap-1 text-xs text-muted-foreground italic">
          <StickyNote className="size-3.5" />
          La tua nota: {ballotSong.note}
        </span>
      ) : votingOpen ? (
        <button
          className="inline-flex h-7 items-center gap-1 rounded-full border px-2.5 text-xs text-muted-foreground hover:text-foreground"
          onClick={onNote}
          type="button"
        >
          <MessageSquarePlus className="size-3.5" />
          Aggiungi una nota
        </button>
      ) : null}
      {song.is_proposal && song.is_mine && votingOpen ? (
        <>
          <Button onClick={onEdit} size="xs" variant="outline">
            <Pencil />
            Modifica proposta
          </Button>
          <Button className="text-destructive" onClick={onDelete} size="xs" variant="ghost">
            <Trash2 />
            Ritira
          </Button>
        </>
      ) : null}
    </div>
  )
}
