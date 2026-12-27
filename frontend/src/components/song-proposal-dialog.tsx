import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Mic, Plus, Trash2, X } from 'lucide-react'
import { useState } from 'react'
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
import { ApiError } from '@/lib/api'
import {
  ballotKey,
  createSongProposal,
  deleteSongProposal,
  overviewKey,
  updateSongProposal,
} from '@/lib/site-user'
import { SLOT_PRESETS } from '@/lib/slot-presets'
import { cn } from '@/lib/utils'

/** Proposta già esistente da modificare (solo la propria, finché è in attesa). */
export type EditableProposal = {
  id: number
  title: string
  link: string | null
  public_notes: string
  slots: { id: number; display_name: string; family: string; selected: boolean }[]
}

type Row = {
  key: string
  id: number | null
  display_name: string
  family: string | null
  i_play: boolean
}

const textareaClass =
  'min-h-20 w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30'

let rowCounter = 0
const newKey = () => `row-${++rowCounter}`

function rowsFrom(proposal: EditableProposal | null): Row[] {
  return (proposal?.slots ?? []).map((slot) => ({
    key: newKey(),
    id: slot.id,
    display_name: slot.display_name,
    family: slot.family,
    i_play: slot.selected,
  }))
}

function invalidate(queryClient: ReturnType<typeof useQueryClient>, confetturaId: number) {
  void queryClient.invalidateQueries({ queryKey: ballotKey(confetturaId) })
  void queryClient.invalidateQueries({ queryKey: overviewKey(confetturaId) })
}

// Proponi o modifica una canzone (06 §11.3). Si salva subito, indipendentemente
// dal voto: gli strumenti e "lo suono io" sono facoltativi.
export function SongProposalDialog({
  confetturaId,
  open,
  proposal,
  onClose,
}: {
  confetturaId: number
  open: boolean
  proposal: EditableProposal | null
  onClose: () => void
}) {
  return (
    <Dialog onOpenChange={(next) => !next && onClose()} open={open}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        {open ? (
          <ProposalForm
            confetturaId={confetturaId}
            key={proposal?.id ?? 'new'}
            onClose={onClose}
            proposal={proposal}
          />
        ) : null}
      </DialogContent>
    </Dialog>
  )
}

function ProposalForm({
  confetturaId,
  proposal,
  onClose,
}: {
  confetturaId: number
  proposal: EditableProposal | null
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const [title, setTitle] = useState(proposal?.title ?? '')
  const [link, setLink] = useState(proposal?.link ?? '')
  const [note, setNote] = useState(proposal?.public_notes ?? '')
  const [rows, setRows] = useState<Row[]>(() => rowsFrom(proposal))
  const [custom, setCustom] = useState('')

  const save = useMutation({
    mutationFn: async () => {
      const payload = {
        title: title.trim(),
        link: link.trim() || null,
        note: note.trim(),
        slots: rows
          .filter((row) => row.display_name.trim())
          .map((row) => ({
            id: row.id,
            display_name: row.display_name.trim(),
            family: row.family,
            i_play: row.i_play,
          })),
      }
      if (proposal) await updateSongProposal(proposal.id, payload)
      else await createSongProposal(confetturaId, payload)
    },
    onSuccess: () => {
      invalidate(queryClient, confetturaId)
      toast.success(proposal ? 'Proposta aggiornata.' : 'Canzone proposta. Grazie!')
      onClose()
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : 'Salvataggio non riuscito.'),
  })

  function addRow(name: string, family: string | null) {
    const clean = name.trim()
    if (!clean) return
    setRows((current) => [
      ...current,
      { key: newKey(), id: null, display_name: clean, family, i_play: false },
    ])
  }

  const removedWithCandidates = proposal
    ? proposal.slots.filter((slot) => !rows.some((row) => row.id === slot.id)).length
    : 0

  return (
    <form
      className="space-y-5"
      onSubmit={(event) => {
        event.preventDefault()
        if (title.trim()) save.mutate()
      }}
    >
      <DialogHeader>
        <DialogTitle>{proposal ? 'Modifica la tua proposta' : 'Proponi una canzone'}</DialogTitle>
        <DialogDescription>
          Tutti la vedranno come <strong>proposta</strong> finché l’organizzazione non la
          accetta. Puoi modificarla o ritirarla fino ad allora.
        </DialogDescription>
      </DialogHeader>

      <div className="space-y-2">
        <Label htmlFor="proposal-title">Titolo</Label>
        <Input
          autoFocus
          id="proposal-title"
          maxLength={200}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="Es. Heroes – David Bowie"
          required
          value={title}
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="proposal-link">Link (facoltativo)</Label>
        <Input
          id="proposal-link"
          maxLength={500}
          onChange={(event) => setLink(event.target.value)}
          placeholder="https://…"
          type="url"
          value={link}
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="proposal-note">Note (facoltative)</Label>
        <textarea
          className={textareaClass}
          id="proposal-note"
          maxLength={2000}
          onChange={(event) => setNote(event.target.value)}
          placeholder="Es. tonalità, versione, perché ti piace…"
          value={note}
        />
      </div>

      <div className="space-y-2">
        <p className="text-sm font-medium">Strumenti necessari (facoltativi)</p>
        <div className="flex flex-wrap gap-1.5">
          {SLOT_PRESETS.map((preset) => (
            <button
              className="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs hover:border-primary/60 hover:bg-muted"
              key={preset}
              onClick={() => addRow(preset, preset)}
              type="button"
            >
              <Plus className="size-3" />
              {preset}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <Input
            aria-label="Altro strumento"
            maxLength={100}
            onChange={(event) => setCustom(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.preventDefault()
                addRow(custom, null)
                setCustom('')
              }
            }}
            placeholder="Altro strumento…"
            value={custom}
          />
          <Button
            onClick={() => {
              addRow(custom, null)
              setCustom('')
            }}
            type="button"
            variant="outline"
          >
            Aggiungi
          </Button>
        </div>
        {rows.length > 0 ? (
          <ul className="divide-y rounded-lg border">
            {rows.map((row) => (
              <li className="flex items-center gap-2 px-3 py-2" key={row.key}>
                <Input
                  aria-label="Nome dello strumento"
                  className="h-8"
                  maxLength={100}
                  onChange={(event) =>
                    setRows((current) =>
                      current.map((item) =>
                        item.key === row.key
                          ? { ...item, display_name: event.target.value }
                          : item,
                      ),
                    )
                  }
                  value={row.display_name}
                />
                <button
                  aria-pressed={row.i_play}
                  className={cn(
                    'inline-flex h-8 shrink-0 items-center gap-1 rounded-full border px-2.5 text-xs transition',
                    row.i_play
                      ? 'border-primary bg-primary text-primary-foreground'
                      : 'text-muted-foreground hover:border-primary/60',
                  )}
                  onClick={() =>
                    setRows((current) =>
                      current.map((item) =>
                        item.key === row.key ? { ...item, i_play: !item.i_play } : item,
                      ),
                    )
                  }
                  title="Ti candidi su questo strumento (non è un'assegnazione)"
                  type="button"
                >
                  <Mic className="size-3" />
                  Lo suono io
                </button>
                <Button
                  aria-label={`Togli ${row.display_name}`}
                  onClick={() =>
                    setRows((current) => current.filter((item) => item.key !== row.key))
                  }
                  size="icon-xs"
                  type="button"
                  variant="ghost"
                >
                  <X />
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-muted-foreground">
            Puoi anche non indicarli: li aggiungerà l’organizzazione.
          </p>
        )}
        {removedWithCandidates > 0 ? (
          <p className="text-xs text-amber-700 dark:text-amber-300">
            Togliendo uno strumento già salvato si cancellano anche le candidature su di esso.
          </p>
        ) : null}
      </div>

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button onClick={onClose} type="button" variant="outline">
          Annulla
        </Button>
        <Button disabled={!title.trim() || save.isPending} type="submit">
          {save.isPending ? 'Salvo…' : proposal ? 'Salva modifiche' : 'Proponi'}
        </Button>
      </div>
    </form>
  )
}

// Ritira una propria proposta in attesa: spariscono anche le candidature.
export function DeleteProposalDialog({
  confetturaId,
  proposal,
  onClose,
}: {
  confetturaId: number
  proposal: { id: number; title: string } | null
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const remove = useMutation({
    mutationFn: (songId: number) => deleteSongProposal(songId),
    onSuccess: () => {
      invalidate(queryClient, confetturaId)
      toast.success('Proposta ritirata.')
      onClose()
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : 'Non è stato possibile ritirarla.'),
  })
  return (
    <AlertDialog onOpenChange={(next) => !next && !remove.isPending && onClose()} open={proposal !== null}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Ritirare la proposta?</AlertDialogTitle>
          <AlertDialogDescription>
            «{proposal?.title}» sparirà per tutti, insieme alle candidature su di essa.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={remove.isPending}>Annulla</AlertDialogCancel>
          <AlertDialogAction
            className="bg-destructive text-white hover:bg-destructive/90"
            disabled={remove.isPending}
            onClick={(event) => {
              event.preventDefault()
              if (proposal) remove.mutate(proposal.id)
            }}
          >
            <Trash2 />
            {remove.isPending ? 'Ritiro…' : 'Ritira'}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
