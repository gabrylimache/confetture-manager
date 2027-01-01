import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  closestCenter,
  DndContext,
  DragOverlay,
  KeyboardSensor,
  pointerWithin,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import type { DragEndEvent } from '@dnd-kit/core'
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  CircleDashed,
  Download,
  ExternalLink,
  Eye,
  EyeOff,
  FileDown,
  LockKeyhole,
  GripVertical,
  Music2,
  Pencil,
  Plus,
  RotateCcw,
  UnlockKeyhole,
  Info,
  MessageSquareText,
  Shuffle,
  Sparkles,
  Trash2,
  UsersRound,
  X,
} from 'lucide-react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { NotificationBell } from '@/components/notification-bell'
import { FavoriteMark, VoterWishes } from '@/components/voter-wishes'
import { PdfDownloadButton } from '@/components/pdf-download-button'
import { WorkspaceProposals } from '@/components/workspace-proposals'
import {
  type AdminNotification,
  notificationVerb,
  useMarkNotificationsRead,
  useNotifications,
} from '@/lib/notifications'
import {
  DeleteConfirmDialog,
  type DeleteTarget,
} from '@/components/delete-confirm-dialog'
import { SlotBuilder } from '@/components/slot-builder'
import type { SlotDraft } from '@/lib/slot-presets'
import {
  type FormEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from 'react'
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
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { ApiError, apiFetch } from '@/lib/api'
import type { components } from '@/lib/api-types'

type Workspace = components['schemas']['WorkspaceRead']
type WorkspaceSong = components['schemas']['WorkspaceSongRead']
type WorkspaceSlot = components['schemas']['WorkspaceSlotRead']
type WorkspaceMusician = components['schemas']['WorkspaceMusicianRead']
type WorkspaceSongUpdate = components['schemas']['WorkspaceSongUpdate']
type WorkspaceSlotUpdate = components['schemas']['WorkspaceSlotUpdate']
type WorkspaceSlotBatchCreate = components['schemas']['WorkspaceSlotBatchCreate']
type WorkspaceAssignmentCreate =
  components['schemas']['WorkspaceAssignmentCreate']
type WorkspaceAssignmentMove = components['schemas']['WorkspaceAssignmentMove']
type WorkspaceSongOrderUpdate =
  components['schemas']['WorkspaceSongOrderUpdate']
type WorkspaceEdit =
  | {
      kind: 'assignment'
      payload: WorkspaceAssignmentCreate
    }
  | { kind: 'lock'; assignmentId: number; locked: boolean }
  | { kind: 'unassign'; assignmentId: number; musicianName: string }
  | { kind: 'song'; songId: number; payload: WorkspaceSongUpdate }
  | { kind: 'slot'; slotId: number; payload: WorkspaceSlotUpdate }
  | {
      kind: 'add-slot'
      songId: number
      payload: WorkspaceSlotBatchCreate
    }
  | { kind: 'move-assignment'; payload: WorkspaceAssignmentMove }
  | { kind: 'song-order'; payload: WorkspaceSongOrderUpdate }
type WorkspaceDragData =
  | {
      kind: 'candidate'
      songId: number
      slotId: number
      musicianId: number
      musicianName: string
    }
  | {
      kind: 'assignment'
      sourceSlotId: number
      musicianId: number
      musicianName: string
    }
  | { kind: 'song'; songId: number; title: string }
type WorkspaceDropData =
  | WorkspaceDragData
  | { kind: 'slot'; slotId: number }
type SongFilter =
  | 'all'
  | 'incomplete'
  | 'almost_complete'
  | 'slots_to_decide'
  | 'hidden'
type MusicianFilter =
  | 'all'
  | 'without_assignments'
  | 'few_songs'
  | 'above_threshold'

const workspaceKey = (confetturaId: number) => [
  'confettura-workspace',
  confetturaId,
]
const snapshotsKey = (confetturaId: number) => [
  'confettura-snapshots',
  confetturaId,
]

function getErrorMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : 'Non è stato possibile completare la richiesta.'
}

function getWorkspaceDragData(value: unknown): WorkspaceDragData | null {
  if (typeof value !== 'object' || value === null || !('kind' in value)) {
    return null
  }
  const data = value as Record<string, unknown>
  if (
    data.kind === 'candidate' &&
    typeof data.songId === 'number' &&
    typeof data.slotId === 'number' &&
    typeof data.musicianId === 'number' &&
    typeof data.musicianName === 'string'
  ) {
    return {
      kind: 'candidate',
      songId: data.songId,
      slotId: data.slotId,
      musicianId: data.musicianId,
      musicianName: data.musicianName,
    }
  }
  if (
    data.kind === 'assignment' &&
    typeof data.sourceSlotId === 'number' &&
    typeof data.musicianId === 'number' &&
    typeof data.musicianName === 'string'
  ) {
    return {
      kind: 'assignment',
      sourceSlotId: data.sourceSlotId,
      musicianId: data.musicianId,
      musicianName: data.musicianName,
    }
  }
  if (
    data.kind === 'song' &&
    typeof data.songId === 'number' &&
    typeof data.title === 'string'
  ) {
    return { kind: 'song', songId: data.songId, title: data.title }
  }
  return null
}

function getWorkspaceDropData(value: unknown): WorkspaceDropData | null {
  if (typeof value !== 'object' || value === null || !('kind' in value)) {
    return null
  }
  const data = value as Record<string, unknown>
  if (data.kind === 'slot' && typeof data.slotId === 'number') {
    return { kind: 'slot', slotId: data.slotId }
  }
  return getWorkspaceDragData(value)
}

function formatDate(date: string): string {
  return new Date(`${date}T00:00:00`).toLocaleDateString('it-IT', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

function SongStatusBadge({ song }: { song: WorkspaceSong }) {
  switch (song.status) {
    case 'complete':
      return (
        <Badge className="border-green-200 bg-green-100 text-green-900 dark:border-green-900 dark:bg-green-950 dark:text-green-100">
          <CheckCircle2 aria-hidden="true" />
          Completo
        </Badge>
      )
    case 'almost_complete':
      return (
        <Badge className="border-amber-200 bg-amber-100 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
          <AlertTriangle aria-hidden="true" />
          Quasi completo
        </Badge>
      )
    case 'hidden':
      return (
        <Badge className="border-border bg-muted text-muted-foreground">
          <EyeOff aria-hidden="true" />
          Nascosto
        </Badge>
      )
    case 'incomplete':
      return (
        <Badge variant="destructive">
          <AlertCircle aria-hidden="true" />
          Incompleto
        </Badge>
      )
  }
}

function DraggableCandidate({
    song,
    slot,
    candidate,
    isPending,
    onAssign,
  }: {
    song: WorkspaceSong
    slot: WorkspaceSlot
    candidate: WorkspaceSlot['candidates'][number]
    isPending: boolean
    onAssign: (
      song: WorkspaceSong,
      slot: WorkspaceSlot,
      candidate: WorkspaceSlot['candidates'][number],
    ) => void
  }) {
    const { setNodeRef, listeners, attributes, transform, isDragging } =
      useDraggable({
        id: `candidate-${slot.id}-${candidate.musician_id}`,
        data: {
          kind: 'candidate',
          songId: song.id,
          slotId: slot.id,
          musicianId: candidate.musician_id,
          musicianName: candidate.musician_name,
        } satisfies WorkspaceDragData,
        disabled: isPending || Boolean(slot.assignment?.is_locked),
      })

    return (
      <span
        className={`inline-flex items-center gap-0.5 ${isDragging ? 'opacity-40' : ''}`}
        ref={setNodeRef}
        style={{ transform: CSS.Translate.toString(transform) }}
      >
        <Button
          disabled={isPending || Boolean(slot.assignment?.is_locked)}
          onClick={() => onAssign(song, slot, candidate)}
          size="xs"
          title={
            slot.assignment?.is_locked
              ? 'Sblocca lo slot prima di modificare l’assegnazione'
              : `Assegna ${candidate.musician_name}`
          }
          variant="secondary"
        >
          {song.fans.some((fan) => fan.musician_id === candidate.musician_id) ? (
            <FavoriteMark />
          ) : null}
          {candidate.musician_name}
        </Button>
        <Button
          aria-label={`Trascina ${candidate.musician_name} sullo slot`}
          className="cursor-grab touch-none active:cursor-grabbing"
          disabled={isPending || Boolean(slot.assignment?.is_locked)}
          size="icon-xs"
          title="Trascina sullo slot per assegnare"
          variant="ghost"
          {...attributes}
          {...listeners}
        >
          <GripVertical aria-hidden="true" />
        </Button>
      </span>
    )
}

function DraggableAssignment({
    slot,
    isPending,
  }: {
    slot: WorkspaceSlot
    isPending: boolean
  }) {
    const assignment = slot.assignment
    const { setNodeRef, listeners, attributes, transform, isDragging } =
      useDraggable({
        id: `assignment-${slot.id}`,
        data: {
          kind: 'assignment',
          sourceSlotId: slot.id,
          musicianId: assignment?.musician_id,
          musicianName: assignment?.musician_name ?? '',
        } satisfies WorkspaceDragData,
        disabled: isPending || assignment === null || assignment.is_locked,
      })

    if (!assignment) return null

    return (
      <span
        className={`inline-flex items-center gap-1 ${isDragging ? 'opacity-40' : ''}`}
        ref={setNodeRef}
        style={{ transform: CSS.Translate.toString(transform) }}
      >
        <span className="flex items-center gap-2">
          {assignment.is_locked ? (
            <LockKeyhole
              aria-label="Assegnazione bloccata"
              className="size-4 text-blue-700 dark:text-blue-300"
            />
          ) : (
            <Music2
              aria-hidden="true"
              className="size-4 text-muted-foreground"
            />
          )}
          <span>{assignment.musician_name}</span>
          {assignment.reason && <ReasonHint reason={assignment.reason} />}
          {assignment.is_locked && (
            <Badge className="border-blue-200 bg-blue-100 text-blue-900 dark:border-blue-900 dark:bg-blue-950 dark:text-blue-100">
              Bloccata
            </Badge>
          )}
        </span>
        {!assignment.is_locked && (
          <Button
            aria-label={`Trascina ${assignment.musician_name} per spostare o scambiare`}
            className="cursor-grab touch-none active:cursor-grabbing"
            disabled={isPending}
            size="icon-xs"
            title="Trascina su uno slot libero per spostare o su uno assegnato per scambiare"
            variant="ghost"
            {...attributes}
            {...listeners}
          >
            <GripVertical aria-hidden="true" />
          </Button>
        )}
      </span>
    )
}

// Motivo della scelta dell'algoritmo: un'icona piccola, testo al passaggio.
function ReasonHint({ reason }: { reason: string }) {
  return (
    <span className="group relative inline-flex">
      <span
        aria-label={`Perché: ${reason}`}
        className="grid size-4 cursor-help place-items-center rounded-full text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
        role="img"
        tabIndex={0}
      >
        <Info aria-hidden="true" className="size-3.5" />
      </span>
      <span
        className="phone-tip pointer-events-none absolute bottom-full left-1/2 z-30 mb-1.5 w-56 -translate-x-1/2 rounded-md border bg-popover px-2.5 py-1.5 text-xs text-popover-foreground opacity-0 shadow-md transition-opacity group-focus-within:opacity-100 group-hover:opacity-100"
        role="tooltip"
      >
        <span className="font-medium">Scelta dell’algoritmo: </span>
        {reason}
      </span>
    </span>
  )
}

function SlotDropTarget({
    slotId,
    children,
  }: {
    slotId: number
    children: ReactNode
  }) {
    const { isOver, setNodeRef } = useDroppable({
      id: `slot-${slotId}`,
      data: { kind: 'slot', slotId },
    })

    return (
      <TableRow
        className={isOver ? 'bg-primary/10 ring-2 ring-inset ring-primary/40' : ''}
        ref={setNodeRef}
      >
        {children}
      </TableRow>
    )
}

// Simbolino «novità non viste» accanto al titolo (richiesta 2026-12-27).
function SongNewsDot({
  news,
  onMarkRead,
}: {
  news: AdminNotification[]
  onMarkRead: () => void
}) {
  return (
    <span className="group relative inline-flex shrink-0">
      <button
        aria-label={`${news.length === 1 ? '1 novità' : `${news.length} novità`} non vista: segna come vista`}
        className="grid size-5 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring"
        onClick={onMarkRead}
        type="button"
      >
        <span className="relative flex size-2.5">
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-sky-400 opacity-60" />
          <span className="relative inline-flex size-2.5 rounded-full bg-sky-500" />
        </span>
      </button>
      <span
        className="phone-tip pointer-events-none absolute top-full left-0 z-30 mt-1.5 w-72 rounded-md border bg-popover px-3 py-2 text-xs text-popover-foreground opacity-0 shadow-md transition-opacity group-focus-within:opacity-100 group-hover:opacity-100"
        role="tooltip"
      >
        {news.slice(0, 4).map((item) => (
          <span className="mb-1.5 block last:mb-0" key={item.id}>
            <span className="font-medium">
              {item.musician_name} {notificationVerb(item.kind)}
            </span>
            {item.details.slice(0, 3).map((line) => (
              <span className="block text-muted-foreground" key={line}>
                {line}
              </span>
            ))}
          </span>
        ))}
        {news.length > 4 && (
          <span className="block text-muted-foreground">e altre {news.length - 4}…</span>
        )}
        <span className="mt-1.5 block border-t pt-1.5 text-muted-foreground">
          Clic sul pallino: segna visto solo questo brano.
        </span>
      </span>
    </span>
  )
}

function SongCard({
  song,
  workspace,
  isPending,
  onAssign,
  onLock,
  onUnassign,
  onEditSong,
  onSaveTitle,
  onEditSlot,
  onToggleRequired,
  onAddSlot,
  onShowCandidates,
  onToggleHidden,
  onDelete,
  news,
  onMarkNewsRead,
}: {
  news: AdminNotification[]
  onMarkNewsRead: (songId: number) => void
  song: WorkspaceSong
  workspace: Workspace
  isPending: boolean
  onAssign: (
    song: WorkspaceSong,
    slot: WorkspaceSlot,
    candidate: WorkspaceSlot['candidates'][number],
  ) => void
  onLock: (assignmentId: number, locked: boolean) => void
  onUnassign: (assignmentId: number, musicianName: string) => void
  onEditSong: (song: WorkspaceSong) => void
  onSaveTitle: (songId: number, title: string) => void
  onEditSlot: (slot: WorkspaceSlot) => void
  onToggleRequired: (slot: WorkspaceSlot, required: boolean) => void
  onAddSlot: (song: WorkspaceSong) => void
  onShowCandidates: (slot: WorkspaceSlot) => void
  onToggleHidden: (song: WorkspaceSong) => void
  onDelete: (target: DeleteTarget) => void
}) {
  const [editingTitle, setEditingTitle] = useState(false)
  const [titleDraft, setTitleDraft] = useState(song.title)
  const cancelTitleEdit = useRef(false)
  const decisionsBySlot = new Map(
    workspace.slots_to_decide.map((decision) => [
      decision.slot_id,
      decision,
    ]),
  )
  const {
    attributes: sortAttributes,
    isDragging,
    listeners: sortListeners,
    setNodeRef: setSortableNodeRef,
    transform,
    transition,
  } = useSortable({
    id: `song-${song.id}`,
    data: { kind: 'song', songId: song.id, title: song.title } satisfies WorkspaceDragData,
    disabled: isPending,
  })

  function saveTitle() {
    if (cancelTitleEdit.current) {
      cancelTitleEdit.current = false
      return
    }
    const title = titleDraft.trim()
    setEditingTitle(false)
    if (title && title !== song.title) onSaveTitle(song.id, title)
    else setTitleDraft(song.title)
  }

  return (
    <div
      className={isDragging ? 'z-10 opacity-40' : ''}
      id={`workspace-song-${song.id}`}
      ref={setSortableNodeRef}
      style={{
        transform: CSS.Transform.toString(transform),
        transition,
      }}
    >
      <AccordionItem
        className={`rounded-xl border px-4 shadow-sm ${
          song.status === 'complete'
            ? 'border-green-200 bg-green-50/50 dark:border-green-950 dark:bg-green-950/20'
            : song.status === 'almost_complete'
              ? 'border-amber-200 bg-amber-50/50 dark:border-amber-950 dark:bg-amber-950/20'
              : song.status === 'hidden'
                ? 'border-border bg-muted/50'
                : 'border-red-200 bg-red-50/40 dark:border-red-950 dark:bg-red-950/20'
        }`}
        value={String(song.id)}
      >
        <div className="flex flex-wrap items-center gap-x-2 max-lg:pt-3 lg:flex-nowrap">
          <Button
            aria-label={`Riordina ${song.title}`}
            className="cursor-grab touch-none active:cursor-grabbing"
            disabled={isPending}
            size="icon-sm"
            title="Trascina per riordinare i brani"
            variant="ghost"
            {...sortAttributes}
            {...sortListeners}
          >
            <GripVertical aria-hidden="true" />
          </Button>
          <div className="flex min-w-0 flex-1 items-center gap-3 max-lg:basis-[calc(100%-3rem)]">
            <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-background/80 text-sm font-semibold text-muted-foreground">
              {song.position + 1}
            </span>
            {editingTitle ? (
              <Input
                aria-label={`Modifica titolo ${song.title}`}
                autoFocus
                className="h-9 min-w-0"
                disabled={isPending}
                maxLength={2000}
                onBlur={saveTitle}
                onChange={(event) => setTitleDraft(event.target.value)}
                onClick={(event) => event.stopPropagation()}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    event.preventDefault()
                    event.currentTarget.blur()
                  } else if (event.key === 'Escape') {
                    event.preventDefault()
                    cancelTitleEdit.current = true
                    setTitleDraft(song.title)
                    setEditingTitle(false)
                  }
                }}
                value={titleDraft}
              />
            ) : (
              <button
                className="min-w-0 rounded-sm text-left wrap-anywhere lg:truncate font-semibold outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                disabled={isPending}
                onClick={() => {
                  setTitleDraft(song.title)
                  setEditingTitle(true)
                }}
                title="Fai clic per modificare il titolo"
                type="button"
              >
                {song.title}
              </button>
            )}
            {news.length > 0 && (
              <SongNewsDot news={news} onMarkRead={() => onMarkNewsRead(song.id)} />
            )}
          </div>
          <div className="min-w-0 max-lg:flex-1">
          <AccordionTrigger className="min-w-0 flex-1 items-center gap-4 py-3 hover:no-underline lg:py-4">
          <div className="flex min-w-0 flex-1 flex-col gap-3 text-left sm:flex-row sm:items-center sm:justify-end">
            <div className="flex flex-wrap items-center gap-2 sm:justify-end">
              <SongStatusBadge song={song} />
              {song.missing_voice && song.status !== 'hidden' && (
                <Badge className="border-amber-200 bg-amber-100 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
                  <AlertTriangle aria-hidden="true" />
                  Voce mancante
                </Badge>
              )}
              {song.is_admin_validated && (
                <Badge className="border-green-200 bg-green-100 text-green-900 dark:border-green-900 dark:bg-green-950 dark:text-green-100">
                  <CheckCircle2 aria-hidden="true" />
                  Validato
                </Badge>
              )}
              {song.fans.length > 0 && (
                <Badge title="«Ci tengo»" variant="outline">
                  <FavoriteMark />
                  {song.fans.length}
                </Badge>
              )}
              {song.voter_notes.length > 0 && (
                <Badge title="Note di chi ha votato" variant="outline">
                  <MessageSquareText aria-label="Note" />
                  {song.voter_notes.length}
                </Badge>
              )}
              <Badge variant="outline">
                {song.covered_required_slots}/{song.required_slots} obbligatori
              </Badge>
            </div>
          </div>
        </AccordionTrigger>
          </div>
          <Button
            aria-label={song.status === 'hidden' ? `Mostra ${song.title}` : `Nascondi ${song.title}`}
            className="ml-auto shrink-0"
            disabled={isPending}
            onClick={() => onToggleHidden(song)}
            size="icon-sm"
            title={song.status === 'hidden' ? 'Mostra brano' : 'Nascondi brano'}
            variant="outline"
          >
            {song.status === 'hidden' ? (
              <Eye aria-hidden="true" />
            ) : (
              <EyeOff aria-hidden="true" />
            )}
          </Button>
          <Button
            aria-label={`Cancella ${song.title}`}
            className="shrink-0 text-destructive hover:bg-destructive/10 hover:text-destructive"
            disabled={isPending}
            onClick={() => onDelete({ kind: 'song', id: song.id, title: song.title })}
            size="icon-sm"
            title="Cancella brano"
            variant="outline"
          >
            <Trash2 aria-hidden="true" />
          </Button>
        </div>

      <AccordionContent className="pb-4">
        <div className="space-y-4 border-t border-border/70 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted-foreground">
              {song.tonality && <span>Tonalità: {song.tonality}</span>}
              {song.public_notes && <span>{song.public_notes}</span>}
              {song.admin_notes && (
                <span className="italic">Nota admin: {song.admin_notes}</span>
              )}
            </div>
            <Button
              disabled={isPending}
              onClick={() => onEditSong(song)}
              size="sm"
              variant="outline"
            >
              <Pencil aria-hidden="true" />
              Note e tonalità
            </Button>
          </div>

          <VoterWishes fans={song.fans} notes={song.voter_notes} />

          {song.slots.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Questo brano non ha slot strumentali.
            </p>
          ) : (
            <Table className="stack-table">
              <TableHeader>
                <TableRow>
                  <TableHead>Slot</TableHead>
                  <TableHead>Assegnazione</TableHead>
                  <TableHead>Candidati · clicca o trascina per assegnare</TableHead>
                  <TableHead>Proposte extra</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {song.slots.map((slot) => {
                  const decision = decisionsBySlot.get(slot.id)
                  return (
                    <SlotDropTarget key={slot.id} slotId={slot.id}>
                      <TableCell className="min-w-36">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium">{slot.display_name}</span>
                          <Button
                            aria-label={`Cancella lo slot ${slot.display_name} di ${song.title}`}
                            className="text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                            disabled={isPending}
                            onClick={() =>
                              onDelete({
                                kind: 'slot',
                                id: slot.id,
                                title: slot.display_name,
                                songTitle: song.title,
                              })
                            }
                            size="icon-xs"
                            title="Cancella slot"
                            variant="ghost"
                          >
                            <X aria-hidden="true" />
                          </Button>
                          <Button
                            disabled={isPending}
                            onClick={() =>
                              void onToggleRequired(slot, !slot.is_required)
                            }
                            size="xs"
                            variant={slot.is_required ? 'outline' : 'secondary'}
                          >
                            {slot.is_required ? 'Obbligatorio' : 'Facoltativo'}
                          </Button>
                          {decision && (
                            <Badge className="border-orange-200 bg-orange-100 text-orange-950 dark:border-orange-900 dark:bg-orange-950 dark:text-orange-100">
                              <AlertTriangle aria-hidden="true" />
                              {decision.kind === 'TIE'
                                ? 'Pareggio'
                                : 'Doppio ruolo'}
                            </Badge>
                          )}
                        </div>
                        <p className="mt-1 text-xs text-muted-foreground">
                          {slot.family}
                          {slot.is_vocal ? ' · voce' : ''}
                        </p>
                        {slot.admin_notes && (
                          <p className="mt-1 text-xs italic text-muted-foreground">
                            {slot.admin_notes}
                          </p>
                        )}
                        <Button
                          className="mt-2"
                          disabled={isPending}
                          onClick={() => onEditSlot(slot)}
                          size="xs"
                          variant="ghost"
                        >
                          <Pencil aria-hidden="true" />
                          Modifica slot
                        </Button>
                        <Button
                          className="mt-2"
                          disabled={isPending}
                          onClick={() => onShowCandidates(slot)}
                          size="xs"
                          variant="outline"
                        >
                          <UsersRound aria-hidden="true" />
                          Candidati e proposte
                        </Button>
                      </TableCell>
                      <TableCell className="min-w-40" data-label="Assegnazione">
                        {slot.assignment ? (
                          <div className="flex flex-col items-start gap-2 max-md:flex-row max-md:flex-wrap max-md:items-center">
                            <DraggableAssignment
                              isPending={isPending}
                              slot={slot}
                            />
                            <Button
                              disabled={isPending}
                              onClick={() =>
                                onLock(
                                  slot.assignment!.id,
                                  !slot.assignment!.is_locked,
                                )
                              }
                              size="xs"
                              variant="outline"
                            >
                              {slot.assignment.is_locked ? (
                                <UnlockKeyhole aria-hidden="true" />
                              ) : (
                                <LockKeyhole aria-hidden="true" />
                              )}
                              {slot.assignment.is_locked ? 'Sblocca' : 'Blocca'}
                            </Button>
                            {!slot.assignment.is_locked && (
                              <Button
                                className="text-muted-foreground"
                                disabled={isPending}
                                onClick={() =>
                                  onUnassign(
                                    slot.assignment!.id,
                                    slot.assignment!.musician_name,
                                  )
                                }
                                size="xs"
                                title="Toglie l'assegnazione; la candidatura resta"
                                variant="ghost"
                              >
                                <X aria-hidden="true" />
                                Disassegna
                              </Button>
                            )}
                          </div>
                        ) : (
                          <span className="text-sm text-muted-foreground">
                            Da assegnare
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="min-w-44 whitespace-normal" data-label="Candidati · tocca per assegnare">
                        {slot.candidates.length > 0 ? (
                          <div className="flex flex-wrap gap-1.5">
                            {slot.candidates.map((candidate) => (
                              candidate.musician_id ===
                              slot.assignment?.musician_id ? (
                                <Badge
                                  className="border-green-200 bg-green-100 text-green-900 dark:border-green-900 dark:bg-green-950 dark:text-green-100"
                                  key={candidate.musician_id}
                                >
                                  <CheckCircle2 aria-hidden="true" />
                                  {song.fans.some(
                                    (fan) => fan.musician_id === candidate.musician_id,
                                  ) ? (
                                    <FavoriteMark />
                                  ) : null}
                                  {candidate.musician_name} · assegnato
                                </Badge>
                              ) : (
                                <DraggableCandidate
                                  key={candidate.musician_id}
                                  candidate={candidate}
                                  isPending={isPending}
                                  onAssign={onAssign}
                                  slot={slot}
                                  song={song}
                                />
                              )
                            ))}
                          </div>
                        ) : (
                          <span className="text-muted-foreground">Nessuna</span>
                        )}
                      </TableCell>
                      <TableCell className="min-w-52 whitespace-normal" data-label="Proposte extra">
                        {slot.extra_suggestions.length > 0 ? (
                          <div className="space-y-2">
                            {slot.extra_suggestions.map((group, index) => (
                              <div
                                className="flex flex-wrap items-center gap-1.5"
                                key={`${group.load_delta}-${index}`}
                              >
                                <Badge
                                  className="font-normal"
                                  title="Brani assegnati rispetto alla media dello strumento"
                                  variant="outline"
                                >
                                  {group.load_delta > 0 ? '+' : ''}
                                  {group.load_delta.toFixed(1)}
                                </Badge>
                                {group.candidates.map((candidate) => (
                                  <Badge
                                    className={
                                      candidate.warning
                                        ? 'border-amber-200 bg-amber-100 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100'
                                        : 'font-normal'
                                    }
                                    key={candidate.musician_id}
                                    variant={
                                      candidate.warning ? 'outline' : 'secondary'
                                    }
                                  >
                                    {candidate.warning && (
                                      <AlertTriangle aria-label="Carico elevato" />
                                    )}
                                    {candidate.musician_name}
                                  </Badge>
                                ))}
                              </div>
                            ))}
                          </div>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </TableCell>
                    </SlotDropTarget>
                  )
                })}
              </TableBody>
            </Table>
          )}
          <Button
            disabled={isPending}
            onClick={() => onAddSlot(song)}
            size="sm"
            variant="outline"
          >
            <Plus aria-hidden="true" />
            Aggiungi slot
          </Button>
        </div>
      </AccordionContent>
      </AccordionItem>
    </div>
  )
}

function MusicianStatus({ musician }: { musician: WorkspaceMusician }) {
  if (musician.is_critical) {
    return (
      <Badge variant="destructive">
        <AlertCircle aria-hidden="true" />
        {musician.critical_kind === 'NO_SONGS'
          ? 'Senza brani'
          : 'Sotto la soglia'}
      </Badge>
    )
  }
  if (musician.is_high_load) {
    return (
      <Badge className="border-amber-200 bg-amber-100 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
        <AlertTriangle aria-hidden="true" />
        Carico elevato
      </Badge>
    )
  }
  if (musician.is_below_family_average) {
    return (
      <Badge variant="secondary">
        <CircleDashed aria-hidden="true" />
        Sotto la media famiglia
      </Badge>
    )
  }
  return <span className="text-sm text-muted-foreground">Regolare</span>
}

function SongEditorDialog({
  song,
  pending,
  onOpenChange,
  onSave,
}: {
  song: WorkspaceSong | null
  pending: boolean
  onOpenChange: (open: boolean) => void
  onSave: (songId: number, values: WorkspaceSongUpdate) => void
}) {
  const [tonality, setTonality] = useState(song?.tonality ?? '')
  const [publicNotes, setPublicNotes] = useState(song?.public_notes ?? '')
  const [adminNotes, setAdminNotes] = useState(song?.admin_notes ?? '')

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!song) return
    onSave(song.id, {
      tonality: tonality.trim() || null,
      public_notes: publicNotes,
      admin_notes: adminNotes,
    })
  }

  return (
    <Dialog onOpenChange={onOpenChange} open={song !== null}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Note e tonalità</DialogTitle>
          <DialogDescription>{song?.title}</DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={submit}>
          <div className="space-y-2">
            <Label htmlFor="workspace-song-tonality">Tonalità</Label>
            <Input
              id="workspace-song-tonality"
              maxLength={50}
              onChange={(event) => setTonality(event.target.value)}
              value={tonality}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="workspace-song-public-notes">Note pubbliche</Label>
            <textarea
              className="min-h-20 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              id="workspace-song-public-notes"
              maxLength={10000}
              onChange={(event) => setPublicNotes(event.target.value)}
              value={publicNotes}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="workspace-song-admin-notes">
              Note amministrative
            </Label>
            <textarea
              className="min-h-20 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              id="workspace-song-admin-notes"
              maxLength={10000}
              onChange={(event) => setAdminNotes(event.target.value)}
              value={adminNotes}
            />
          </div>
          <DialogFooter>
            <Button
              disabled={pending}
              onClick={() => onOpenChange(false)}
              type="button"
              variant="outline"
            >
              Annulla
            </Button>
            <Button disabled={pending || song === null} type="submit">
              Salva
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function NewSongDialog({
  open,
  pending,
  onOpenChange,
  onSave,
}: {
  open: boolean
  pending: boolean
  onOpenChange: (open: boolean) => void
  onSave: (payload: components['schemas']['ManualSongCreate']) => void
}) {
  const [title, setTitle] = useState('')
  const [tonality, setTonality] = useState('')
  const [publicNotes, setPublicNotes] = useState('')

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const normalizedTitle = title.trim()
    if (!normalizedTitle) return
    onSave({
      title: normalizedTitle,
      notes: '',
      tonality: tonality.trim() || null,
      public_notes: publicNotes.trim(),
      slots: [],
    })
  }

  return (
    <Dialog
      onOpenChange={(nextOpen) => {
        if (!pending) onOpenChange(nextOpen)
        if (!nextOpen && !pending) {
          setTitle('')
          setTonality('')
          setPublicNotes('')
        }
      }}
      open={open}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Nuova canzone</DialogTitle>
          <DialogDescription>
            Il brano verrà aggiunto in fondo alla scaletta. Potrai aggiungere
            slot e candidature dopo la creazione.
          </DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={submit}>
          <div className="space-y-2">
            <Label htmlFor="new-song-title">Titolo</Label>
            <Input
              autoFocus
              id="new-song-title"
              maxLength={2000}
              onChange={(event) => setTitle(event.target.value)}
              required
              value={title}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="new-song-tonality">Tonalità (opzionale)</Label>
            <Input
              id="new-song-tonality"
              maxLength={50}
              onChange={(event) => setTonality(event.target.value)}
              value={tonality}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="new-song-public-notes">
              Note pubbliche (opzionali)
            </Label>
            <textarea
              className="min-h-20 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              id="new-song-public-notes"
              maxLength={10000}
              onChange={(event) => setPublicNotes(event.target.value)}
              value={publicNotes}
            />
          </div>
          <DialogFooter>
            <Button
              disabled={pending}
              onClick={() => onOpenChange(false)}
              type="button"
              variant="outline"
            >
              Annulla
            </Button>
            <Button disabled={pending || !title.trim()} type="submit">
              {pending ? 'Creazione…' : 'Crea canzone'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function SlotEditorDialog({
  slot,
  pending,
  onOpenChange,
  onSave,
}: {
  slot: WorkspaceSlot | null
  pending: boolean
  onOpenChange: (open: boolean) => void
  onSave: (slotId: number, values: WorkspaceSlotUpdate) => void
}) {
  const [displayName, setDisplayName] = useState(slot?.display_name ?? '')
  const [adminNotes, setAdminNotes] = useState(slot?.admin_notes ?? '')

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!slot) return
    onSave(slot.id, {
      display_name: displayName,
      admin_notes: adminNotes,
    })
  }

  return (
    <Dialog onOpenChange={onOpenChange} open={slot !== null}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Modifica slot</DialogTitle>
          <DialogDescription>
            Nome e nota amministrativa non modificano le candidature importate.
          </DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={submit}>
          <div className="space-y-2">
            <Label htmlFor="workspace-slot-name">Nome slot</Label>
            <Input
              id="workspace-slot-name"
              maxLength={500}
              onChange={(event) => setDisplayName(event.target.value)}
              required
              value={displayName}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="workspace-slot-admin-notes">
              Note amministrative
            </Label>
            <textarea
              className="min-h-24 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              id="workspace-slot-admin-notes"
              maxLength={10000}
              onChange={(event) => setAdminNotes(event.target.value)}
              value={adminNotes}
            />
          </div>
          <DialogFooter>
            <Button
              disabled={pending}
              onClick={() => onOpenChange(false)}
              type="button"
              variant="outline"
            >
              Annulla
            </Button>
            <Button disabled={pending || slot === null} type="submit">
              Salva
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function AddSlotDialog({
  song,
  pending,
  onOpenChange,
  onSave,
}: {
  song: WorkspaceSong | null
  pending: boolean
  onOpenChange: (open: boolean) => void
  onSave: (songId: number, values: WorkspaceSlotBatchCreate) => void
}) {
  const [rows, setRows] = useState<SlotDraft[]>([])
  const validRows = rows.filter((row) => row.display_name.trim())

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!song || validRows.length === 0) return
    onSave(song.id, {
      slots: validRows.map((row) => ({
        display_name: row.display_name.trim(),
        family: row.family,
        is_required: row.is_required,
      })),
    })
  }

  return (
    <Dialog
      onOpenChange={(open) => {
        if (!open) setRows([])
        onOpenChange(open)
      }}
      open={song !== null}
    >
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Aggiungi slot</DialogTitle>
          <DialogDescription>
            {song?.title}. Gli slot vengono aggiunti in fondo al brano; obbligatorietà e
            famiglia si possono correggere anche dopo.
          </DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={submit}>
          <SlotBuilder
            existingNames={song?.slots.map((slot) => slot.display_name) ?? []}
            idPrefix="workspace-slot"
            onChange={setRows}
            rows={rows}
          />
          <DialogFooter>
            <Button
              disabled={pending}
              onClick={() => onOpenChange(false)}
              type="button"
              variant="outline"
            >
              Annulla
            </Button>
            <Button disabled={pending || song === null || validRows.length === 0} type="submit">
              {validRows.length > 1 ? `Aggiungi ${validRows.length} slot` : 'Aggiungi'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function SlotCandidatesSheet({
  selected,
  musicians,
  pending,
  onOpenChange,
  onAssign,
  onAddCandidate,
  onSaveNote,
}: {
  selected: { song: WorkspaceSong; slot: WorkspaceSlot } | null
  musicians: WorkspaceMusician[]
  pending: boolean
  onOpenChange: (open: boolean) => void
  onAssign: (musicianId: number, allowNonCandidate: boolean) => void
  onAddCandidate: (slotId: number, musicianId: number) => void
  onSaveNote: (slotId: number, note: string) => void
}) {
  const slot = selected?.slot
  const [search, setSearch] = useState('')
  const [adminNotes, setAdminNotes] = useState(slot?.admin_notes ?? '')
  const applications = new Set(slot?.candidates.map((item) => item.musician_id))
  const proposed = new Set(
    slot?.extra_suggestions.flatMap((group) =>
      group.candidates.map((candidate) => candidate.musician_id),
    ),
  )
  const normalizedSearch = search.trim().toLocaleLowerCase('it')
  const matchesSearch = (name: string) =>
    name.toLocaleLowerCase('it').includes(normalizedSearch)
  const manualOptions = musicians.filter(
    (musician) =>
      !applications.has(musician.id) &&
      !proposed.has(musician.id) &&
      matchesSearch(musician.full_name),
  )

  return (
    <Sheet
      onOpenChange={(open) => {
        if (!open) setSearch('')
        onOpenChange(open)
      }}
      open={selected !== null}
    >
      <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader className="pr-12">
          <SheetTitle>
            Candidati e proposte{slot ? ` · ${slot.display_name}` : ''}
          </SheetTitle>
          <SheetDescription>
            {selected?.song.title}. Le proposte extra sono suggerimenti: non
            assegnano il musicista finché non lo scegli.
          </SheetDescription>
        </SheetHeader>
        {selected && slot && (
          <div className="space-y-6 overflow-y-auto px-4 pb-6">
            <div className="space-y-2">
              <Label htmlFor="workspace-candidate-search">
                Cerca un musicista
              </Label>
              <Input
                id="workspace-candidate-search"
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Nome e cognome"
                value={search}
              />
            </div>

            {slot.candidates.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-sm font-semibold">Candidature</h3>
                <div className="space-y-2">
                  {slot.candidates
                    .filter((candidate) => matchesSearch(candidate.musician_name))
                    .map((candidate) => (
                      <div
                        className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3"
                        key={candidate.musician_id}
                      >
                        <span className="flex items-center gap-1.5 font-medium">
                          {selected.song.fans.some(
                            (fan) => fan.musician_id === candidate.musician_id,
                          ) ? (
                            <FavoriteMark />
                          ) : null}
                          {candidate.musician_name}
                        </span>
                        {slot.assignment?.musician_id ===
                        candidate.musician_id ? (
                          <Badge variant="secondary">Assegnato</Badge>
                        ) : (
                          <Button
                            disabled={pending || Boolean(slot.assignment?.is_locked)}
                            onClick={() => onAssign(candidate.musician_id, false)}
                            size="sm"
                          >
                            Assegna
                          </Button>
                        )}
                      </div>
                    ))}
                </div>
              </section>
            )}

            {slot.extra_suggestions.length > 0 && (
              <section className="space-y-3">
                <div>
                  <h3 className="text-sm font-semibold">Proposte extra</h3>
                  <p className="text-xs text-muted-foreground">
                    Ordinate per carico relativo alla famiglia: prima chi ha meno brani.
                  </p>
                </div>
                {slot.extra_suggestions.map((group, index) => {
                  const candidates = group.candidates.filter((candidate) =>
                    matchesSearch(candidate.musician_name),
                  )
                  if (candidates.length === 0) return null
                  return (
                    <div
                      className="space-y-2 rounded-md border p-3"
                      key={`${group.load_delta}-${index}`}
                    >
                      <div className="flex flex-wrap gap-2">
                        <Badge variant="secondary">
                          Scarto carico {group.load_delta > 0 ? '+' : ''}
                          {group.load_delta.toFixed(1)}
                        </Badge>
                      </div>
                      {candidates.map((candidate) => (
                        <div
                          className="flex flex-wrap items-center justify-between gap-3"
                          key={candidate.musician_id}
                        >
                          <span className="flex flex-wrap items-center gap-2">
                            {candidate.musician_name}
                            {candidate.warning && (
                              <Badge className="border-amber-200 bg-amber-100 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
                                <AlertTriangle aria-hidden="true" />
                                Carico elevato
                              </Badge>
                            )}
                          </span>
                          <div className="flex flex-wrap gap-2">
                            {slot.assignment?.musician_id ===
                            candidate.musician_id ? (
                              <Badge variant="secondary">Assegnato</Badge>
                            ) : (
                              <Button
                                disabled={
                                  pending || Boolean(slot.assignment?.is_locked)
                                }
                                onClick={() =>
                                  onAssign(candidate.musician_id, true)
                                }
                                size="sm"
                              >
                                Assegna
                              </Button>
                            )}
                            {!applications.has(candidate.musician_id) && (
                              <Button
                                disabled={pending}
                                onClick={() =>
                                  onAddCandidate(slot.id, candidate.musician_id)
                                }
                                size="sm"
                                variant="outline"
                              >
                                Aggiungi candidatura
                              </Button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )
                })}
              </section>
            )}

            <section className="space-y-2">
              <div>
                <h3 className="text-sm font-semibold">
                  Aggiungi un musicista
                </h3>
                <p className="text-xs text-muted-foreground">
                  Puoi selezionare anche chi non compare nelle proposte. La
                  candidatura viene aggiunta senza assegnare il musicista.
                </p>
              </div>
              {manualOptions.length > 0 ? (
                <div className="space-y-2">
                  {manualOptions.map((musician) => (
                    <div
                      className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3"
                      key={musician.id}
                    >
                      <span className="font-medium">{musician.full_name}</span>
                      <Button
                        disabled={pending}
                        onClick={() => onAddCandidate(slot.id, musician.id)}
                        size="sm"
                        variant="outline"
                      >
                        Aggiungi candidatura
                      </Button>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">
                  Nessun altro musicista corrisponde alla ricerca.
                </p>
              )}
            </section>

            <section className="space-y-2 border-t pt-4">
              <Label htmlFor="workspace-extra-note">
                Nota per il contatto / nota amministrativa
              </Label>
              <textarea
                className="min-h-24 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                id="workspace-extra-note"
                maxLength={10000}
                onChange={(event) => setAdminNotes(event.target.value)}
                placeholder="Es. Contattato il musicista per disponibilità"
                value={adminNotes}
              />
              <p className="text-xs text-muted-foreground">
                La nota è privata e resta collegata allo slot; il contatto si
                gestisce fuori dall’app.
              </p>
              <Button
                disabled={pending || adminNotes === slot.admin_notes}
                onClick={() => onSaveNote(slot.id, adminNotes)}
                size="sm"
                variant="outline"
              >
                Salva nota
              </Button>
            </section>
          </div>
        )}
      </SheetContent>
    </Sheet>
  )
}

function WorkspaceFilters({
  songFilter,
  musicianFilter,
  familyFilter,
  musicianIdFilter,
  families,
  musicians,
  hasPersonalThresholds,
  onSongFilterChange,
  onMusicianFilterChange,
  onFamilyFilterChange,
  onMusicianIdFilterChange,
  onClear,
}: {
  songFilter: SongFilter
  musicianFilter: MusicianFilter
  familyFilter: string
  musicianIdFilter: string
  families: string[]
  musicians: WorkspaceMusician[]
  hasPersonalThresholds: boolean
  onSongFilterChange: (filter: SongFilter) => void
  onMusicianFilterChange: (filter: MusicianFilter) => void
  onFamilyFilterChange: (family: string) => void
  onMusicianIdFilterChange: (musicianId: string) => void
  onClear: () => void
}) {
  const songFilters: { value: SongFilter; label: string }[] = [
    { value: 'all', label: 'Tutti i brani' },
    { value: 'incomplete', label: 'Incompleti' },
    { value: 'almost_complete', label: 'Quasi completi' },
    { value: 'slots_to_decide', label: 'Slot da decidere' },
    { value: 'hidden', label: 'Nascosti' },
  ]
  const musicianFilters: { value: MusicianFilter; label: string }[] = [
    { value: 'all', label: 'Tutti i musicisti' },
    { value: 'without_assignments', label: 'Senza assegnazioni' },
    { value: 'few_songs', label: '1–2 brani' },
    ...(hasPersonalThresholds
      ? [{ value: 'above_threshold' as const, label: 'Sopra soglia' }]
      : []),
  ]

  return (
    <Card className="shadow-none">
      <CardHeader className="pb-3">
        <CardTitle className="text-base">Filtri</CardTitle>
        <CardDescription>
          Restringi la scaletta e l’elenco dei musicisti senza modificare i dati.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Brani</legend>
          <div className="flex flex-wrap gap-2">
            {songFilters.map((filter) => (
              <Button
                aria-pressed={songFilter === filter.value}
                key={filter.value}
                onClick={() => onSongFilterChange(filter.value)}
                size="sm"
                variant={songFilter === filter.value ? 'default' : 'outline'}
              >
                {filter.label}
              </Button>
            ))}
          </div>
        </fieldset>

        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Musicisti</legend>
          <div className="flex flex-wrap gap-2">
            {musicianFilters.map((filter) => (
              <Button
                aria-pressed={musicianFilter === filter.value}
                key={filter.value}
                onClick={() => onMusicianFilterChange(filter.value)}
                size="sm"
                variant={
                  musicianFilter === filter.value ? 'default' : 'outline'
                }
              >
                {filter.label}
              </Button>
            ))}
          </div>
        </fieldset>

        <div className="flex flex-wrap items-end gap-3">
          <label className="grid min-w-52 flex-1 gap-1.5 text-sm">
            Famiglia strumentale
            <select
              className="h-9 rounded-md border border-input bg-background px-3 text-sm"
              onChange={(event) => onFamilyFilterChange(event.target.value)}
              value={familyFilter}
            >
              <option value="">Tutte le famiglie</option>
              {families.map((family) => (
                <option key={family} value={family}>
                  {family}
                </option>
              ))}
            </select>
          </label>
          <label className="grid min-w-52 flex-1 gap-1.5 text-sm">
            Musicista
            <select
              className="h-9 rounded-md border border-input bg-background px-3 text-sm"
              onChange={(event) =>
                onMusicianIdFilterChange(event.target.value)
              }
              value={musicianIdFilter}
            >
              <option value="">Tutti i musicisti</option>
              {musicians.map((musician) => (
                <option key={musician.id} value={musician.id}>
                  {musician.full_name}
                </option>
              ))}
            </select>
          </label>
          {(songFilter !== 'all' ||
            musicianFilter !== 'all' ||
            familyFilter !== '' ||
            musicianIdFilter !== '') && (
            <Button onClick={onClear} size="sm" variant="ghost">
              Azzera filtri
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

function Analytics({ workspace }: { workspace: Workspace }) {
  const { song_summary: songs, musician_summary: musicians } = workspace
  const cards: {
    label: string
    value: number | string
    tone?: 'green' | 'amber' | 'red'
  }[] = [
    { label: 'Brani', value: songs.total },
    {
      label: 'Completi',
      value: `${songs.complete} (${songs.complete_percentage.toFixed(0)}%)`,
      tone: 'green',
    },
    { label: 'Quasi completi', value: songs.almost_complete, tone: 'amber' },
    { label: 'Con 1 slot mancante', value: songs.missing_one },
    { label: 'Con 2 slot mancanti', value: songs.missing_two },
    { label: 'Senza voce', value: songs.without_voice, tone: 'amber' },
    { label: 'Incompleti', value: songs.incomplete, tone: 'red' },
    { label: 'Nascosti', value: songs.hidden },
    { label: 'Con snapshot', value: songs.published_snapshots },
    { label: 'Musicisti', value: musicians.total },
    { label: 'Con assegnazioni', value: musicians.with_assignments },
    { label: 'Senza brani', value: musicians.without_assignments, tone: 'red' },
    { label: 'Un solo brano', value: musicians.with_one_song },
    { label: 'Critici', value: musicians.critical, tone: 'red' },
    {
      label: 'Sotto la media famiglia',
      value: musicians.below_family_average,
    },
    {
      label: 'Carico elevato',
      value: musicians.high_load,
      tone: 'amber',
    },
  ]

  return (
    <section aria-labelledby="analytics-title" className="space-y-4">
      <div>
        <p className="text-sm font-medium text-muted-foreground">PANORAMICA</p>
        <h2 className="mt-1 text-xl font-semibold tracking-tight" id="analytics-title">
          Analytics
        </h2>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 xl:grid-cols-6">
        {cards.map(({ label, value, tone }) => (
          <Card className="shadow-none max-sm:py-0" key={label}>
            <CardContent className="flex items-center justify-between gap-3 p-4 max-sm:h-full max-sm:flex-col max-sm:items-start max-sm:gap-1 max-sm:p-3">
              <span className="text-sm text-muted-foreground">{label}</span>
              <span
                className={`text-2xl font-semibold tabular-nums max-sm:text-xl ${
                  tone === 'red'
                    ? 'text-red-700 dark:text-red-300'
                    : tone === 'amber'
                      ? 'text-amber-700 dark:text-amber-300'
                      : tone === 'green'
                        ? 'text-green-700 dark:text-green-300'
                        : ''
                }`}
              >
                {value}
              </span>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card className="shadow-none">
        <CardHeader className="pb-2">
          <CardTitle className="text-base">Distribuzione per famiglia</CardTitle>
          <CardDescription>
            Carico medio e numero di musicisti per fascia di carico.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {workspace.family_analytics.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Nessuna candidatura strumentale disponibile.
            </p>
          ) : (
            <Table className="stack-table">
              <TableHeader>
                <TableRow>
                  <TableHead>Famiglia</TableHead>
                  <TableHead>Musicisti</TableHead>
                  <TableHead>Carico medio</TableHead>
                  <TableHead>Distribuzione carico</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {workspace.family_analytics.map((family) => (
                  <TableRow key={family.family}>
                    <TableCell className="font-medium">{family.family}</TableCell>
                    <TableCell data-inline data-label="Musicisti">{family.musician_count}</TableCell>
                    <TableCell data-inline data-label="Carico medio">{family.average_load.toFixed(1)}</TableCell>
                    <TableCell className="whitespace-normal" data-label="Distribuzione carico">
                      <div className="flex flex-wrap gap-1.5">
                        {Object.entries(family.load_distribution).map(
                          ([load, count]) => (
                            <Badge key={load} variant="secondary">
                              {load} brani: {count}
                            </Badge>
                          ),
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </section>
  )
}

// Quello che la persona ha scritto votando: lo vede solo l'admin.
function MusicianWishes({ musician }: { musician: WorkspaceMusician }) {
  const { favorite_songs, general_comment, max_songs, song_notes } = musician
  if (!general_comment && !favorite_songs.length && !song_notes.length && max_songs === null) {
    return <span className="text-muted-foreground">—</span>
  }
  return (
    <div className="space-y-1.5 text-sm wrap-anywhere">
      {general_comment ? (
        <p className="whitespace-pre-line">
          <span className="font-medium">Commento:</span> {general_comment}
        </p>
      ) : null}
      {favorite_songs.length > 0 ? (
        <p>
          <span className="inline-flex items-center gap-1 align-middle font-medium">
            <FavoriteMark />
            Ci tiene a:
          </span>{' '}
          {favorite_songs.join(', ')}
        </p>
      ) : null}
      {song_notes.map((note) => (
        <p className="whitespace-pre-line" key={note.song_id}>
          <span className="font-medium">Su «{note.song_title}»:</span> {note.text}
        </p>
      ))}
      {max_songs !== null ? <p>Massimo brani: {max_songs}</p> : null}
    </div>
  )
}

function Musicians({ musicians }: { musicians: WorkspaceMusician[] }) {
  return (
    <Collapsible>
      <Card className="shadow-none">
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-lg">
                <UsersRound aria-hidden="true" className="size-5" />
                Musicisti
                <Badge variant="secondary">{musicians.length}</Badge>
              </CardTitle>
              <CardDescription className="mt-1">
                Commenti, «Ci tengo», carichi e candidature di ogni persona.
              </CardDescription>
            </div>
            <CollapsibleTrigger asChild>
              <Button variant="outline">
                Mostra / nascondi
              </Button>
            </CollapsibleTrigger>
          </div>
        </CardHeader>
        <CollapsibleContent>
          <CardContent className="border-t pt-4">
            {musicians.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Nessun musicista importato.
              </p>
            ) : (
              <Table className="stack-table">
                <TableHeader>
                  <TableRow>
                    <TableHead>Musicista</TableHead>
                    <TableHead>Carico</TableHead>
                    <TableHead>Candidature</TableHead>
                    <TableHead>Assegnati / candidature</TableHead>
                    <TableHead>Famiglia principale</TableHead>
                    <TableHead>Indicatore</TableHead>
                    <TableHead>Cosa ha scritto</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {musicians.map((musician) => (
                    <TableRow key={musician.id}>
                      <TableCell>
                        <span className="font-medium">{musician.full_name}</span>
                        {musician.is_organizer && (
                          <Badge className="ml-2" variant="outline">
                            Organizzatore
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell className="tabular-nums" data-inline data-label="Carico">
                        {musician.load}
                        {musician.suggested_song_limit !== null &&
                          ` / ${musician.suggested_song_limit}`}
                      </TableCell>
                      <TableCell className="tabular-nums" data-inline data-label="Candidature">
                        {musician.applications}
                      </TableCell>
                      <TableCell className="tabular-nums" data-inline data-label="Assegnati / candidature">
                        {musician.load} / {musician.applications} (
                        {(musician.fill * 100).toFixed(0)}%)
                      </TableCell>
                      <TableCell data-inline data-label="Famiglia principale">
                        {musician.main_family ?? '—'}
                      </TableCell>
                      <TableCell data-inline data-label="Indicatore">
                        <MusicianStatus musician={musician} />
                      </TableCell>
                      <TableCell className="min-w-64 whitespace-normal" data-label="Cosa ha scritto">
                        <MusicianWishes musician={musician} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </CollapsibleContent>
      </Card>
    </Collapsible>
  )
}

export function ConfetturaWorkspacePage() {
  const { id } = useParams()
  const confetturaId = Number(id)
  const validId = Number.isInteger(confetturaId) && confetturaId > 0
  const queryClient = useQueryClient()
  const [songFilter, setSongFilter] = useState<SongFilter>('all')
  const [musicianFilter, setMusicianFilter] = useState<MusicianFilter>('all')
  const [familyFilter, setFamilyFilter] = useState('')
  const [musicianIdFilter, setMusicianIdFilter] = useState('')
  const [newSongDialogOpen, setNewSongDialogOpen] = useState(false)
  const [openSongIds, setOpenSongIds] = useState<string[]>([])
  const location = useLocation()
  const notifications = useNotifications()
  const markNewsRead = useMarkNotificationsRead()
  const [songToRevealId, setSongToRevealId] = useState<number | null>(null)
  const [editingSong, setEditingSong] = useState<WorkspaceSong | null>(null)
  const [editingSlot, setEditingSlot] = useState<WorkspaceSlot | null>(null)
  const [addingSlotToSong, setAddingSlotToSong] =
    useState<WorkspaceSong | null>(null)
  const [songToToggleHidden, setSongToToggleHidden] =
    useState<WorkspaceSong | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null)
  const [candidateSheetSlotId, setCandidateSheetSlotId] = useState<number | null>(
    null,
  )
  const [doubleRoleAssignment, setDoubleRoleAssignment] = useState<{
    songTitle: string
    slot: WorkspaceSlot
    musician: WorkspaceSlot['candidates'][number]
    allowNonCandidate: boolean
  } | null>(null)
  const [pendingMoveConfirmation, setPendingMoveConfirmation] =
    useState<WorkspaceAssignmentMove | null>(null)
  const [activeDrag, setActiveDrag] = useState<WorkspaceDragData | null>(null)
  const [publishDialogOpen, setPublishDialogOpen] = useState(false)
  const [pdfMusicianId, setPdfMusicianId] = useState('')
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  const workspace = useQuery({
    queryKey: workspaceKey(confetturaId),
    enabled: validId,
    queryFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/workspace`,
      )
      return (await response.json()) as Workspace
    },
  })
  const publishedSnapshots = useQuery({
    queryKey: snapshotsKey(confetturaId),
    enabled: validId,
    queryFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/snapshots`,
      )
      return (await response.json()) as components['schemas']['PublishedSnapshotRead'][]
    },
  })

  useEffect(() => {
    if (
      songToRevealId === null ||
      !workspace.data?.songs.some((song) => song.id === songToRevealId)
    ) {
      return
    }
    const frame = requestAnimationFrame(() => {
      document
        .getElementById(`workspace-song-${songToRevealId}`)
        ?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      setSongToRevealId(null)
    })
    return () => cancelAnimationFrame(frame)
  }, [songToRevealId, workspace.data?.songs])

  // Arrivo da una notifica (#workspace-song-N): apre il brano e ci scorre.
  // Aggiornato durante il render quando cambia l'hash, senza effetto.
  const [handledHash, setHandledHash] = useState('')
  if (location.hash !== handledHash) {
    setHandledHash(location.hash)
    if (location.hash === '#workspace-proposals') {
      requestAnimationFrame(() =>
        document
          .getElementById('workspace-proposals')
          ?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      )
    }
    const match = /^#workspace-song-(\d+)$/.exec(location.hash)
    if (match) {
      const songId = Number(match[1])
      setSongFilter('all')
      setMusicianFilter('all')
      setFamilyFilter('')
      setMusicianIdFilter('')
      setOpenSongIds((current) =>
        current.includes(String(songId)) ? current : [...current, String(songId)],
      )
      setSongToRevealId(songId)
    }
  }

  const newsBySong = new Map<number, AdminNotification[]>()
  for (const item of notifications.data?.items ?? []) {
    if (item.read_at !== null || item.confettura_id !== confetturaId) continue
    for (const songId of item.unread_song_ids) {
      newsBySong.set(songId, [...(newsBySong.get(songId) ?? []), item])
    }
  }

  const createManualSong = useMutation({
    mutationFn: async (payload: components['schemas']['ManualSongCreate']) => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/structure/manual-song`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
      )
      return (await response.json()) as components['schemas']['SongRead']
    },
    onSuccess: async (song) => {
      setNewSongDialogOpen(false)
      setSongFilter('all')
      setMusicianFilter('all')
      setFamilyFilter('')
      setMusicianIdFilter('')
      setOpenSongIds([String(song.id)])
      setSongToRevealId(song.id)
      await queryClient.invalidateQueries({
        queryKey: workspaceKey(confetturaId),
      })
      toast.success('Canzone aggiunta alla scaletta.')
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })

  const addApplication = useMutation({
    mutationFn: async (input: { slotId: number; musicianId: number }) => {
      await apiFetch('/api/applications', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          instrument_slot_id: input.slotId,
          musician_id: input.musicianId,
        }),
      })
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: workspaceKey(confetturaId),
      })
      toast.success('Candidatura aggiunta.')
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })

  const undo = useMutation({
    mutationFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/undo`,
        { method: 'POST' },
      )
      return (await response.json()) as components['schemas']['AlgorithmUndoRead']
    },
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({
        queryKey: workspaceKey(confetturaId),
      })
      toast.success(
        result.restored
          ? `Annullato: ${result.description}.`
          : 'Non ci sono operazioni da annullare.',
      )
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })

  const runAlgorithm = useMutation({
    mutationFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/algorithm/run`,
        { method: 'POST' },
      )
      return (await response.json()) as components['schemas']['AlgorithmRunRead']
    },
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({
        queryKey: workspaceKey(confetturaId),
      })
      const message =
        result.changed_count === 0
          ? 'Algoritmo completato: nessuna assegnazione modificata.'
          : `Algoritmo completato: ${result.changed_count} assegnazioni modificate.`
      if (result.changed_count === 0) {
        toast.success(message)
        return
      }
      toast.success(message, {
        action: {
          label: 'Annulla',
          onClick: () => undo.mutate(),
        },
      })
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })

  const resolveTies = useMutation({
    mutationFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/algorithm/resolve-ties`,
        { method: 'POST' },
      )
      return (await response.json()) as components['schemas']['AlgorithmRunRead']
    },
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: workspaceKey(confetturaId) })
      toast.success(
        result.resolved_ties_count === 1
          ? '1 pareggio risolto con sorteggio.'
          : `${result.resolved_ties_count} pareggi risolti con sorteggio.`,
        { action: { label: 'Annulla', onClick: () => undo.mutate() } },
      )
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })

  const lockCompleteAssignments = useMutation({
    mutationFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/assignments/lock-complete`,
        { method: 'POST' },
      )
      return (await response.json()) as components['schemas']['WorkspaceBulkLockRead']
    },
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({
        queryKey: workspaceKey(confetturaId),
      })
      toast.success(
        result.locked_count === 0
          ? 'Non ci sono nuove assegnazioni da bloccare nei brani completi.'
          : `${result.locked_count} assegnazioni dei brani completi bloccate.`,
      )
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })

  const publishSnapshot = useMutation({
    mutationFn: async (kind: components['schemas']['PublishRequest']['kind']) => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/publish`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ kind }),
        },
      )
      return (await response.json()) as components['schemas']['PublishedSnapshotRead']
    },
    onSuccess: async (snapshot) => {
      setPublishDialogOpen(false)
      setPdfMusicianId('')
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: snapshotsKey(confetturaId),
        }),
        queryClient.invalidateQueries({
          queryKey: workspaceKey(confetturaId),
        }),
      ])
      toast.success(
        `Snapshot ${snapshot.kind === 'official' ? 'ufficiale' : 'provvisorio'} pubblicato.`,
      )
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })

  const publishToSite = useMutation({
    mutationFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/publish-to-site`,
        { method: 'POST' },
      )
      return (await response.json()) as components['schemas']['PublishToSiteRead']
    },
    onSuccess: (result) => {
      toast.success(
        `Pubblicato sul sito alle ${new Date(result.published_at).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' })}.`,
        {
          action: {
            label: 'Apri sito',
            onClick: () => window.open(result.site_url, '_blank', 'noopener,noreferrer'),
          },
        },
      )
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })

  const editWorkspace = useMutation({
    mutationFn: async (edit: WorkspaceEdit) => {
      let input: RequestInfo | URL
      let init: RequestInit
      switch (edit.kind) {
        case 'assignment':
          input = '/api/assignments'
          init = {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(edit.payload),
          }
          break
        case 'lock':
          input = `/api/assignments/${edit.assignmentId}/${edit.locked ? 'lock' : 'unlock'}`
          init = { method: 'POST' }
          break
        case 'unassign':
          input = `/api/assignments/${edit.assignmentId}`
          init = { method: 'DELETE' }
          break
        case 'song':
          input = `/api/songs/${edit.songId}`
          init = {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(edit.payload),
          }
          break
        case 'slot':
          input = `/api/slots/${edit.slotId}`
          init = {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(edit.payload),
          }
          break
        case 'add-slot':
          input = `/api/songs/${edit.songId}/slots/batch`
          init = {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(edit.payload),
          }
          break
        case 'move-assignment':
          input = '/api/assignments/move'
          init = {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(edit.payload),
          }
          break
        case 'song-order':
          input = `/api/confetture/${confetturaId}/songs/order`
          init = {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(edit.payload),
          }
          break
      }
      await apiFetch(input, init)
      return edit
    },
    onSuccess: async (edit) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: workspaceKey(confetturaId),
        }),
        queryClient.invalidateQueries({
          queryKey: ['confettura-families', confetturaId],
        }),
      ])
      if (edit.kind === 'assignment') {
        toast.success('Assegnazione aggiornata.')
        setDoubleRoleAssignment(null)
      } else if (edit.kind === 'lock') {
        toast.success(
          edit.locked ? 'Assegnazione bloccata.' : 'Assegnazione sbloccata.',
        )
      } else if (edit.kind === 'unassign') {
        toast.success(`${edit.musicianName} disassegnato.`, {
          action: { label: 'Annulla', onClick: () => undo.mutate() },
        })
      } else if (edit.kind === 'song') {
        toast.success('Dati del brano aggiornati.')
        setEditingSong(null)
        setSongToToggleHidden(null)
      } else if (edit.kind === 'slot') {
        toast.success('Slot aggiornato.')
        setEditingSlot(null)
      } else if (edit.kind === 'add-slot') {
        toast.success(
          edit.payload.slots.length === 1
            ? 'Slot aggiunto.'
            : `${edit.payload.slots.length} slot aggiunti.`,
        )
        setAddingSlotToSong(null)
      } else if (edit.kind === 'move-assignment') {
        toast.success('Assegnazione spostata o scambiata.')
        setPendingMoveConfirmation(null)
      } else {
        toast.success('Ordine della scaletta aggiornato.')
      }
    },
    onError: (error, edit) => {
      const message = getErrorMessage(error)
      if (
        edit.kind === 'move-assignment' &&
        message.toLocaleLowerCase('it').includes('doppio ruolo')
      ) {
        setPendingMoveConfirmation(edit.payload)
        return
      }
      toast.error(message)
    },
  })

  function handleDragEnd(event: DragEndEvent) {
    setActiveDrag(null)
    const source = getWorkspaceDragData(event.active.data.current)
    const target = event.over
      ? getWorkspaceDropData(event.over.data.current)
      : null
    if (!source || !target) {
      toast.error('Trascinamento annullato: scegli una destinazione valida.')
      return
    }

    if (source.kind === 'song') {
      if (target.kind !== 'song') {
        toast.error('I brani possono essere rilasciati solo su un altro brano.')
        return
      }
      if (source.songId === target.songId) return
      const songs = workspace.data?.songs
      if (!songs) return
      const sourceIndex = songs.findIndex((song) => song.id === source.songId)
      const targetIndex = songs.findIndex((song) => song.id === target.songId)
      if (sourceIndex < 0 || targetIndex < 0) {
        toast.error('Brano non trovato nella scaletta corrente.')
        return
      }
      editWorkspace.mutate({
        kind: 'song-order',
        payload: {
          ordered_song_ids: arrayMove(songs, sourceIndex, targetIndex).map(
            (song) => song.id,
          ),
        },
      })
      return
    }

    if (target.kind !== 'slot') {
      toast.error('Rilascia il musicista sopra uno slot.')
      return
    }
    if (source.kind === 'assignment') {
      if (source.sourceSlotId === target.slotId) return
      editWorkspace.mutate({
        kind: 'move-assignment',
        payload: {
          source_slot_id: source.sourceSlotId,
          target_slot_id: target.slotId,
          allow_double_role: false,
        },
      })
      return
    }

    const targetSong = workspace.data?.songs.find((item) =>
      item.slots.some((slot) => slot.id === target.slotId),
    )
    const targetSlot = targetSong?.slots.find((item) => item.id === target.slotId)
    const candidate = targetSlot?.candidates.find(
      (item) => item.musician_id === source.musicianId,
    )
    if (!targetSong || !targetSlot || !candidate) {
      toast.error('Il candidato o lo slot non è più disponibile.')
      return
    }
    assignCandidate(targetSong, targetSlot, candidate)
  }

  if (!validId) {
    return (
      <WorkspaceMessage
        title="Confettura non valida"
        description="L’indirizzo non contiene un identificativo valido."
        backToHome
      />
    )
  }

  if (workspace.isPending) {
    return (
      <WorkspaceMessage
        title="Caricamento workspace…"
        description="Stiamo recuperando scaletta e indicatori."
      />
    )
  }

  if (workspace.error || !workspace.data) {
    return (
      <WorkspaceMessage
        title="Workspace non disponibile"
        description={
          workspace.error
            ? getErrorMessage(workspace.error)
            : 'Non è stato possibile caricare i dati della Confettura.'
        }
        backToHome
        onRetry={() => void workspace.refetch()}
      />
    )
  }

  const data = workspace.data
  const latestSnapshot = publishedSnapshots.data?.[0]
  const pdfMusicians = [...data.musicians].sort((left, right) =>
    left.full_name.localeCompare(right.full_name, 'it'),
  )
  const selectedPdfMusicianId = pdfMusicians.some(
    (musician) => String(musician.id) === pdfMusicianId,
  )
    ? pdfMusicianId
    : ''
  const candidateSheetSelection =
    candidateSheetSlotId === null
      ? null
      : data.songs.reduce<{ song: WorkspaceSong; slot: WorkspaceSlot } | null>(
          (selected, song) => {
            const slot = song.slots.find(
              (item) => item.id === candidateSheetSlotId,
            )
            return selected ?? (slot ? { song, slot } : null)
          },
          null,
        )
  const busy =
    runAlgorithm.isPending ||
    resolveTies.isPending ||
    undo.isPending ||
    lockCompleteAssignments.isPending ||
    createManualSong.isPending ||
    addApplication.isPending ||
    publishSnapshot.isPending ||
    publishToSite.isPending ||
    editWorkspace.isPending
  const selectedMusicianId = musicianIdFilter
    ? Number(musicianIdFilter)
    : null
  const decisionsBySlot = new Set(
    data.slots_to_decide.map((decision) => decision.slot_id),
  )
  const families = [
    ...new Set(data.songs.flatMap((song) => song.slots.map((slot) => slot.family))),
  ].sort((left, right) => left.localeCompare(right, 'it'))
  const filteredSongs = data.songs.filter((song) => {
    if (
      songFilter === 'incomplete' &&
      song.status !== 'incomplete'
    ) {
      return false
    }
    if (
      songFilter === 'almost_complete' &&
      song.status !== 'almost_complete'
    ) {
      return false
    }
    if (
      songFilter === 'slots_to_decide' &&
      !song.slots.some((slot) => decisionsBySlot.has(slot.id))
    ) {
      return false
    }
    if (songFilter === 'hidden' && song.status !== 'hidden') return false
    if (
      familyFilter &&
      !song.slots.some(
        (slot) => slot.family.toLocaleLowerCase() === familyFilter.toLocaleLowerCase(),
      )
    ) {
      return false
    }
    if (
      selectedMusicianId !== null &&
      !song.slots.some(
        (slot) =>
          slot.assignment?.musician_id === selectedMusicianId ||
          slot.candidates.some(
            (candidate) => candidate.musician_id === selectedMusicianId,
          ),
      )
    ) {
      return false
    }
    return true
  })
  const filteredMusicians = data.musicians.filter((musician) => {
    if (musicianFilter === 'without_assignments' && musician.load !== 0) {
      return false
    }
    if (
      musicianFilter === 'few_songs' &&
      (musician.load === 0 || musician.load >= 3)
    ) {
      return false
    }
    if (
      musicianFilter === 'above_threshold' &&
      (musician.suggested_song_limit === null || !musician.is_high_load)
    ) {
      return false
    }
    if (
      familyFilter &&
      !Object.keys(musician.family_applications).some(
        (family) =>
          family.toLocaleLowerCase() === familyFilter.toLocaleLowerCase(),
      )
    ) {
      return false
    }
    if (
      selectedMusicianId !== null &&
      musician.id !== selectedMusicianId
    ) {
      return false
    }
    return true
  })
  const hasActiveFilters =
    songFilter !== 'all' ||
    musicianFilter !== 'all' ||
    familyFilter !== '' ||
    musicianIdFilter !== ''

  function assignCandidate(
    song: WorkspaceSong,
    slot: WorkspaceSlot,
    candidate: WorkspaceSlot['candidates'][number],
    allowDoubleRole = false,
    allowNonCandidate = false,
  ) {
    if (slot.assignment?.is_locked) {
      toast.error('Sblocca l’assegnazione prima di modificarla.')
      return
    }
    const hasNonVocalRole =
      !slot.is_vocal &&
      song.slots.some(
        (otherSlot) =>
          otherSlot.id !== slot.id &&
          !otherSlot.is_vocal &&
          otherSlot.assignment?.musician_id === candidate.musician_id,
      )
    if (hasNonVocalRole && !allowDoubleRole) {
      setDoubleRoleAssignment({
        songTitle: song.title,
        slot,
        musician: candidate,
        allowNonCandidate,
      })
      return
    }
    editWorkspace.mutate({
      kind: 'assignment',
      payload: {
        instrument_slot_id: slot.id,
        musician_id: candidate.musician_id,
        allow_double_role: allowDoubleRole,
        allow_non_candidate: allowNonCandidate,
      },
    })
  }

  function assignFromCandidateSheet(
    musicianId: number,
    allowNonCandidate: boolean,
  ) {
    if (!candidateSheetSelection) return
    const musician = data.musicians.find((item) => item.id === musicianId)
    if (!musician) {
      toast.error('Musicista non trovato nella Confettura.')
      return
    }
    assignCandidate(
      candidateSheetSelection.song,
      candidateSheetSelection.slot,
      {
        musician_id: musician.id,
        musician_name: musician.full_name,
      },
      false,
      allowNonCandidate,
    )
  }

  return (
    <DndContext
      collisionDetection={(args) => {
        const source = getWorkspaceDragData(args.active.data.current)
        if (source?.kind === 'song') {
          const songCollisions = pointerWithin(args).filter(({ id }) =>
            String(id).startsWith('song-'),
          )
          if (songCollisions.length > 0) return songCollisions
        } else {
          const slotCollisions = pointerWithin(args).filter(({ id }) =>
            String(id).startsWith('slot-'),
          )
          if (slotCollisions.length > 0) return slotCollisions
        }
        return closestCenter(args)
      }}
      onDragCancel={() => setActiveDrag(null)}
      onDragEnd={handleDragEnd}
      onDragStart={(event) => {
        setActiveDrag(getWorkspaceDragData(event.active.data.current))
      }}
      sensors={sensors}
    >
    <main className="min-h-svh bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-5 py-4 sm:px-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Button asChild variant="ghost">
              <Link to="/admin">
                <ArrowLeft aria-hidden="true" />
                Tutte le Confetture
              </Link>
            </Button>
            <Badge
              className={
                data.confettura.is_public_current
                  ? 'border-green-200 bg-green-100 text-green-900 dark:border-green-900 dark:bg-green-950 dark:text-green-100'
                  : ''
              }
              variant={data.confettura.is_public_current ? 'outline' : 'secondary'}
            >
              {data.confettura.is_public_current ? 'Attuale' : 'Archiviata'}
            </Badge>
            <NotificationBell />
          </div>

          <div className="flex flex-col justify-between gap-4 xl:flex-row xl:items-end">
            <div>
              <h1 className="text-3xl font-semibold tracking-tight">
                {data.confettura.name}
              </h1>
              <p className="mt-1 text-sm text-muted-foreground">
                {formatDate(data.confettura.event_date)}
                {data.confettura.form_url && (
                  <>
                    {' · '}
                    <a
                      className="inline-flex items-center gap-1 underline-offset-4 hover:text-foreground hover:underline"
                      href={data.confettura.form_url}
                      rel="noreferrer"
                      target="_blank"
                    >
                      Apri il modulo
                      <ExternalLink aria-hidden="true" className="size-3.5" />
                    </a>
                  </>
                )}
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
              <Button
                className="max-sm:col-span-2"
                disabled={busy}
                onClick={() => lockCompleteAssignments.mutate()}
                variant="outline"
              >
                {lockCompleteAssignments.isPending
                  ? 'Blocco…'
                  : 'Blocca assegnazioni brani completi'}
              </Button>
              <Button
                disabled={busy}
                onClick={() => runAlgorithm.mutate()}
              >
                <Sparkles aria-hidden="true" />
                {runAlgorithm.isPending ? 'Esecuzione…' : 'Esegui algoritmo'}
              </Button>
              <Button
                disabled={busy}
                onClick={() => undo.mutate()}
                variant="outline"
              >
                <RotateCcw aria-hidden="true" />
                Annulla
              </Button>
              <Button
                disabled={busy}
                onClick={() => setPublishDialogOpen(true)}
                variant="outline"
              >
                Pubblica
              </Button>
              {latestSnapshot ? (
                <>
                  <PdfDownloadButton
                    url={`/api/confetture/${confetturaId}/pdf`}
                    variant="outline"
                  >
                    PDF
                  </PdfDownloadButton>
                  <Button
                    disabled={busy}
                    onClick={() => publishToSite.mutate()}
                    variant="outline"
                  >
                    {publishToSite.isPending
                      ? 'Pubblicazione…'
                      : 'Pubblica sul sito'}
                  </Button>
                </>
              ) : (
                <Button
                  aria-label="Pubblica uno snapshot prima di scaricare il PDF"
                  disabled
                  title="Pubblica uno snapshot prima di scaricare il PDF"
                  variant="outline"
                >
                  <FileDown aria-hidden="true" />
                  PDF
                </Button>
              )}
              <Button
                aria-label="Esporta JSON non ancora disponibile"
                disabled
                title="Esporta JSON non ancora disponibile"
                variant="outline"
              >
                <Download aria-hidden="true" />
                Esporta JSON
              </Button>
            </div>
          </div>

          <nav aria-label="Gestione Confettura" className="flex flex-wrap gap-2">
            <Button
              className="w-full sm:hidden"
              onClick={() =>
                document
                  .getElementById('setlist-title')
                  ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
              }
              size="sm"
              variant="secondary"
            >
              <Music2 aria-hidden="true" />
              Vai ai brani
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link to={`/admin/confetture/${confetturaId}/structure`}>
                Struttura brani
              </Link>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link to={`/admin/confetture/${confetturaId}/families`}>
                Famiglie
              </Link>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link to={`/admin/confetture/${confetturaId}/csv`}>
                Importazione CSV
              </Link>
            </Button>
          </nav>
        </div>
      </header>

      <div className="mx-auto max-w-7xl space-y-8 px-5 py-8 sm:px-8">
        <section aria-labelledby="snapshots-title">
          <Card>
            <CardHeader>
              <CardTitle id="snapshots-title">Snapshot pubblicati</CardTitle>
              <CardDescription>
                Le pubblicazioni precedenti restano immutate quando cambia la
                scaletta di lavoro.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {publishedSnapshots.isPending ? (
                <p className="text-sm text-muted-foreground">
                  Caricamento snapshot…
                </p>
              ) : publishedSnapshots.error ? (
                <p className="text-sm text-destructive">
                  {getErrorMessage(publishedSnapshots.error)}
                </p>
              ) : publishedSnapshots.data.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  Non ci sono ancora snapshot pubblicati.
                </p>
              ) : (
                <ul className="space-y-2">
                  {publishedSnapshots.data.map((snapshot) => (
                    <li
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2"
                      key={snapshot.id}
                    >
                      <Badge
                        variant={
                          snapshot.kind === 'official' ? 'default' : 'secondary'
                        }
                      >
                        {snapshot.kind === 'official'
                          ? 'Ufficiale'
                          : 'Provvisoria'}
                      </Badge>
                      <time
                        className="text-sm text-muted-foreground"
                        dateTime={snapshot.published_at}
                      >
                        {new Date(snapshot.published_at).toLocaleString('it-IT')}
                      </time>
                    </li>
                  ))}
                </ul>
              )}
              {latestSnapshot && (
                <div className="mt-4 flex flex-wrap items-end gap-3 border-t pt-4">
                  <div className="min-w-56 space-y-2">
                    <label
                      className="text-sm font-medium"
                      htmlFor="personal-pdf-musician"
                    >
                      PDF personale per musicista
                    </label>
                    <select
                      className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50"
                      id="personal-pdf-musician"
                      onChange={(event) => setPdfMusicianId(event.target.value)}
                      value={selectedPdfMusicianId}
                    >
                      <option value="">Seleziona musicista</option>
                      {pdfMusicians.map((musician) => (
                        <option key={musician.id} value={musician.id}>
                          {musician.full_name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <PdfDownloadButton
                    disabled={!selectedPdfMusicianId}
                    url={`/api/confetture/${confetturaId}/pdf?musician_id=${encodeURIComponent(selectedPdfMusicianId)}`}
                    variant="outline"
                  >
                    Scarica PDF personale
                  </PdfDownloadButton>
                </div>
              )}
            </CardContent>
          </Card>
        </section>

        {data.slots_to_decide.length > 0 && (
          <Card className="border-orange-300 bg-orange-50/70 shadow-none dark:border-orange-950 dark:bg-orange-950/30">
            <CardContent className="flex flex-wrap items-center gap-3 p-4">
              <AlertTriangle
                aria-hidden="true"
                className="size-5 text-orange-700 dark:text-orange-300"
              />
              <p className="text-sm font-medium">
                {data.slots_to_decide.length} slot da decidere per pareggio o
                doppio ruolo.
              </p>
              {data.slots_to_decide.some((decision) => decision.kind === 'TIE') && (
                <Button
                  className="ml-auto"
                  disabled={busy}
                  onClick={() => resolveTies.mutate()}
                  size="sm"
                  title="Sceglie a sorte tra i candidati perfettamente pari. Stessi dati, stesso risultato; si può annullare."
                  variant="outline"
                >
                  <Shuffle aria-hidden="true" />
                  {resolveTies.isPending ? 'Sorteggio…' : 'Sorteggia i pareggi'}
                </Button>
              )}
            </CardContent>
          </Card>
        )}

        <Analytics workspace={data} />
        <WorkspaceFilters
          familyFilter={familyFilter}
          families={families}
          hasPersonalThresholds={data.musicians.some(
            (musician) => musician.suggested_song_limit !== null,
          )}
          musicianFilter={musicianFilter}
          musicianIdFilter={musicianIdFilter}
          musicians={data.musicians}
          onClear={() => {
            setSongFilter('all')
            setMusicianFilter('all')
            setFamilyFilter('')
            setMusicianIdFilter('')
          }}
          onFamilyFilterChange={setFamilyFilter}
          onMusicianFilterChange={setMusicianFilter}
          onMusicianIdFilterChange={setMusicianIdFilter}
          onSongFilterChange={setSongFilter}
          songFilter={songFilter}
        />
        <Musicians musicians={filteredMusicians} />

        <WorkspaceProposals
          onDecided={() =>
            queryClient.invalidateQueries({ queryKey: workspaceKey(confetturaId) })
          }
          onMarkRead={(songId) => markNewsRead.mutate({ song_id: songId })}
          proposals={data.proposals}
          unreadSongIds={new Set(newsBySong.keys())}
        />

        <section aria-labelledby="setlist-title" className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="text-sm font-medium text-muted-foreground">
                SCALETTA DI LAVORO
              </p>
              <h2
                className="mt-1 text-xl font-semibold tracking-tight"
                id="setlist-title"
              >
                Brani
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-sm text-muted-foreground">
                {hasActiveFilters
                  ? `${filteredSongs.length} di ${data.songs.length} brani`
                  : `${data.songs.length} brani`}{' '}
                · seleziona un brano per vedere slot e candidature
              </p>
              <Button
                disabled={busy}
                onClick={() => setNewSongDialogOpen(true)}
                size="sm"
              >
                <Plus aria-hidden="true" />
                Nuova canzone
              </Button>
            </div>
          </div>

          {data.songs.length === 0 ? (
            <Card className="border-dashed bg-background shadow-none">
              <CardContent className="flex flex-col items-center gap-3 px-6 py-12 text-center">
                <Music2
                  aria-hidden="true"
                  className="size-8 text-muted-foreground"
                />
                <div>
                  <h3 className="font-medium">La scaletta è vuota</h3>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Aggiungi o importa i brani dalla struttura della Confettura.
                  </p>
                </div>
                <Button asChild variant="outline">
                  <Link to={`/admin/confetture/${confetturaId}/structure`}>
                    Apri struttura brani
                  </Link>
                </Button>
              </CardContent>
            </Card>
          ) : filteredSongs.length === 0 ? (
            <Card className="border-dashed bg-background shadow-none">
              <CardContent className="flex flex-col items-center gap-3 px-6 py-10 text-center">
                <Music2
                  aria-hidden="true"
                  className="size-8 text-muted-foreground"
                />
                <div>
                  <h3 className="font-medium">
                    Nessun brano corrisponde ai filtri
                  </h3>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Modifica i criteri o azzera i filtri per rivedere la scaletta.
                  </p>
                </div>
                <Button
                  onClick={() => {
                    setSongFilter('all')
                    setMusicianFilter('all')
                    setFamilyFilter('')
                    setMusicianIdFilter('')
                  }}
                  variant="outline"
                >
                  Azzera filtri
                </Button>
              </CardContent>
            </Card>
          ) : (
            <SortableContext
              items={filteredSongs.map((song) => `song-${song.id}`)}
              strategy={verticalListSortingStrategy}
            >
              <Accordion
                className="gap-3"
                onValueChange={setOpenSongIds}
                type="multiple"
                value={openSongIds}
              >
                {filteredSongs.map((song) => (
                  <SongCard
                    isPending={busy}
                    key={song.id}
                    news={newsBySong.get(song.id) ?? []}
                    onMarkNewsRead={(songId) => markNewsRead.mutate({ song_id: songId })}
                    onAddSlot={setAddingSlotToSong}
                    onSaveTitle={(songId, title) =>
                      editWorkspace.mutate({
                        kind: 'song',
                        songId,
                        payload: {
                          title,
                          public_notes: song.public_notes,
                          admin_notes: song.admin_notes,
                        },
                      })
                    }
                    onAssign={assignCandidate}
                    onEditSlot={setEditingSlot}
                    onEditSong={setEditingSong}
                    onLock={(assignmentId, locked) =>
                      editWorkspace.mutate({
                        kind: 'lock',
                        assignmentId,
                        locked,
                      })
                    }
                    onUnassign={(assignmentId, musicianName) =>
                      editWorkspace.mutate({
                        kind: 'unassign',
                        assignmentId,
                        musicianName,
                      })
                    }
                    onDelete={setDeleteTarget}
                    onToggleHidden={setSongToToggleHidden}
                    onShowCandidates={(slot) =>
                      setCandidateSheetSlotId(slot.id)
                    }
                    onToggleRequired={(slot, required) =>
                      editWorkspace.mutate({
                        kind: 'slot',
                        slotId: slot.id,
                        payload: { is_required: required },
                      })
                    }
                    song={song}
                    workspace={data}
                  />
                ))}
              </Accordion>
            </SortableContext>
          )}
        </section>

        <footer className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t py-4 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5">
            <AlertCircle aria-hidden="true" className="size-3.5 text-red-700" />
            Incompleto / musicista critico
          </span>
          <span className="flex items-center gap-1.5">
            <AlertTriangle
              aria-hidden="true"
              className="size-3.5 text-amber-700"
            />
            Voce mancante / avviso non bloccante
          </span>
          <span className="flex items-center gap-1.5">
            <CheckCircle2
              aria-hidden="true"
              className="size-3.5 text-green-700"
            />
            Completo
          </span>
          <span className="flex items-center gap-1.5">
            <EyeOff aria-hidden="true" className="size-3.5" />
            Nascosto
          </span>
          <span className="flex items-center gap-1.5">
            <LockKeyhole
              aria-hidden="true"
              className="size-3.5 text-blue-700"
            />
            Assegnazione bloccata
          </span>
          <span className="flex items-center gap-1.5">
            <AlertTriangle
              aria-hidden="true"
              className="size-3.5 text-orange-700"
            />
            Slot da decidere
          </span>
        </footer>
      </div>

      <Dialog
        onOpenChange={(open) => {
          if (!publishSnapshot.isPending) setPublishDialogOpen(open)
        }}
        open={publishDialogOpen}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Pubblica uno snapshot</DialogTitle>
            <DialogDescription>
              Lo snapshot conserverà i brani visibili e le assegnazioni di
              questo momento. Le modifiche successive alla scaletta non lo
              cambieranno.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              disabled={publishSnapshot.isPending}
              onClick={() => publishSnapshot.mutate('provisional')}
              variant="outline"
            >
              {publishSnapshot.isPending
                ? 'Pubblicazione…'
                : 'Pubblica provvisoria'}
            </Button>
            <Button
              disabled={publishSnapshot.isPending}
              onClick={() => publishSnapshot.mutate('official')}
            >
              Pubblica ufficiale
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <SongEditorDialog
        key={editingSong?.id ?? 'closed-song'}
        onOpenChange={(open) => {
          if (!open) setEditingSong(null)
        }}
        onSave={(songId, payload) =>
          editWorkspace.mutate({ kind: 'song', songId, payload })
        }
        pending={editWorkspace.isPending}
        song={editingSong}
      />
      <SlotEditorDialog
        key={editingSlot?.id ?? 'closed-slot'}
        onOpenChange={(open) => {
          if (!open) setEditingSlot(null)
        }}
        onSave={(slotId, payload) =>
          editWorkspace.mutate({ kind: 'slot', slotId, payload })
        }
        pending={editWorkspace.isPending}
        slot={editingSlot}
      />
      <AddSlotDialog
        key={addingSlotToSong?.id ?? 'closed-add-slot'}
        onOpenChange={(open) => {
          if (!open) setAddingSlotToSong(null)
        }}
        onSave={(songId, payload) =>
          editWorkspace.mutate({ kind: 'add-slot', songId, payload })
        }
        pending={editWorkspace.isPending}
        song={addingSlotToSong}
      />
      <SlotCandidatesSheet
        key={candidateSheetSlotId ?? 'closed-candidates'}
        musicians={data.musicians}
        onAssign={assignFromCandidateSheet}
        onAddCandidate={(slotId, musicianId) =>
          addApplication.mutate({ slotId, musicianId })
        }
        onOpenChange={(open) => {
          if (!open) setCandidateSheetSlotId(null)
        }}
        onSaveNote={(slotId, note) =>
          editWorkspace.mutate({
            kind: 'slot',
            slotId,
            payload: { admin_notes: note },
          })
        }
        pending={busy}
        selected={candidateSheetSelection}
      />
      <NewSongDialog
        onOpenChange={setNewSongDialogOpen}
        onSave={(payload) => createManualSong.mutate(payload)}
        open={newSongDialogOpen}
        pending={createManualSong.isPending}
      />

      <DeleteConfirmDialog
        onClose={() => setDeleteTarget(null)}
        onDeleted={async () => {
          await Promise.all([
            queryClient.invalidateQueries({ queryKey: workspaceKey(confetturaId) }),
            queryClient.invalidateQueries({
              queryKey: ['confettura-families', confetturaId],
            }),
          ])
        }}
        target={deleteTarget}
      />
      <AlertDialog
        onOpenChange={(open) => {
          if (!open && !editWorkspace.isPending) setSongToToggleHidden(null)
        }}
        open={songToToggleHidden !== null}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {songToToggleHidden?.status === 'hidden'
                ? 'Mostrare di nuovo il brano?'
                : 'Nascondere il brano?'}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {songToToggleHidden?.status === 'hidden'
                ? `“${songToToggleHidden.title}” tornerà nella scaletta attiva con assegnazioni e candidature conservate.`
                : `“${songToToggleHidden?.title}” non verrà elaborato dall’algoritmo né conteggiato nei carichi; candidature e assegnazioni restano conservate.`}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={editWorkspace.isPending}>
              Annulla
            </AlertDialogCancel>
            <AlertDialogAction
              disabled={editWorkspace.isPending || songToToggleHidden === null}
              onClick={(event) => {
                event.preventDefault()
                if (songToToggleHidden) {
                  editWorkspace.mutate({
                    kind: 'song',
                    songId: songToToggleHidden.id,
                    payload: {
                      tonality: songToToggleHidden.tonality,
                      public_notes: songToToggleHidden.public_notes,
                      admin_notes: songToToggleHidden.admin_notes,
                      is_hidden: songToToggleHidden.status !== 'hidden',
                    },
                  })
                }
              }}
            >
              {songToToggleHidden?.status === 'hidden'
                ? 'Mostra brano'
                : 'Nascondi brano'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog
        onOpenChange={(open) => {
          if (!open && !editWorkspace.isPending) setDoubleRoleAssignment(null)
        }}
        open={doubleRoleAssignment !== null}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Confermare il doppio ruolo?</AlertDialogTitle>
            <AlertDialogDescription>
              {doubleRoleAssignment
                ? `${doubleRoleAssignment.musician.musician_name} ha già uno slot non vocale nel brano “${doubleRoleAssignment.songTitle}”. Assegnare anche “${doubleRoleAssignment.slot.display_name}” forza un doppio ruolo non vocale (MUS-3).`
                : 'Il musicista ha già un ruolo non vocale in questo brano.'}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={editWorkspace.isPending}>
              Annulla
            </AlertDialogCancel>
            <AlertDialogAction
              disabled={editWorkspace.isPending || doubleRoleAssignment === null}
              onClick={(event) => {
                event.preventDefault()
                if (!doubleRoleAssignment) return
                editWorkspace.mutate({
                  kind: 'assignment',
                  payload: {
                    instrument_slot_id: doubleRoleAssignment.slot.id,
                    musician_id: doubleRoleAssignment.musician.musician_id,
                    allow_double_role: true,
                    allow_non_candidate:
                      doubleRoleAssignment.allowNonCandidate,
                  },
                })
              }}
            >
              Conferma assegnazione
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <AlertDialog
        onOpenChange={(open) => {
          if (!open && !editWorkspace.isPending) {
            setPendingMoveConfirmation(null)
          }
        }}
        open={pendingMoveConfirmation !== null}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Confermare il doppio ruolo?</AlertDialogTitle>
            <AlertDialogDescription>
              Il server ha rilevato che lo spostamento crea un doppio ruolo non
              vocale. Confermando, l’assegnazione sarà salvata; altrimenti
              l’operazione resta annullata.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel
              disabled={editWorkspace.isPending}
              onClick={() => {
                setPendingMoveConfirmation(null)
                toast.info('Spostamento annullato.')
              }}
            >
              Annulla
            </AlertDialogCancel>
            <AlertDialogAction
              disabled={
                editWorkspace.isPending || pendingMoveConfirmation === null
              }
              onClick={(event) => {
                event.preventDefault()
                if (pendingMoveConfirmation) {
                  editWorkspace.mutate({
                    kind: 'move-assignment',
                    payload: {
                      ...pendingMoveConfirmation,
                      allow_double_role: true,
                    },
                  })
                }
              }}
            >
              Conferma spostamento
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </main>
    <DragOverlay>
      {activeDrag && (
        <div className="rounded-lg border bg-background px-3 py-2 text-sm font-medium shadow-lg">
          {activeDrag.kind === 'song'
            ? `Brano: ${activeDrag.title}`
            : activeDrag.musicianName}
        </div>
      )}
    </DragOverlay>
    </DndContext>
  )
}

function WorkspaceMessage({
  title,
  description,
  backToHome = false,
  onRetry,
}: {
  title: string
  description: string
  backToHome?: boolean
  onRetry?: () => void
}) {
  return (
    <main className="grid min-h-svh place-items-center bg-muted/30 p-6">
      <Card className="w-full max-w-lg">
        <CardHeader>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        {(backToHome || onRetry) && (
          <CardContent className="flex flex-wrap gap-2">
            {backToHome && (
              <Button asChild variant="outline">
                <Link to="/admin">
                  <ArrowLeft aria-hidden="true" />
                  Torna alle Confetture
                </Link>
              </Button>
            )}
            {onRetry && (
              <Button onClick={onRetry} variant="outline">
                Riprova
              </Button>
            )}
          </CardContent>
        )}
      </Card>
    </main>
  )
}
