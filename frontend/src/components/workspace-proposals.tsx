import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, ExternalLink, Lightbulb, X } from 'lucide-react'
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
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { VoterWishes } from '@/components/voter-wishes'
import { ApiError, apiFetch } from '@/lib/api'
import type { components } from '@/lib/api-types'
import { timeAgo } from '@/lib/notifications'

type Proposal = components['schemas']['WorkspaceProposalRead']
type Decision = { proposal: Proposal; accept: boolean }
const REASON_MAX = 500

// Canzoni proposte dagli utenti, in attesa di decisione (06 §11.3).
export function WorkspaceProposals({
  proposals,
  unreadSongIds,
  onMarkRead,
  onDecided,
}: {
  proposals: Proposal[]
  unreadSongIds: Set<number>
  onMarkRead: (songId: number) => void
  onDecided: () => Promise<unknown>
}) {
  const queryClient = useQueryClient()
  const [decision, setDecision] = useState<Decision | null>(null)
  const [reason, setReason] = useState('')
  const decide = useMutation({
    mutationFn: async ({ proposal, accept }: Decision) => {
      await apiFetch(`/api/songs/${proposal.id}/proposal/${accept ? 'accept' : 'reject'}`, {
        method: 'POST',
        ...(accept
          ? {}
          : {
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ reason: reason.trim() }),
            }),
      })
      return { proposal, accept }
    },
    onSuccess: async ({ proposal, accept }) => {
      if (unreadSongIds.has(proposal.id)) onMarkRead(proposal.id)
      await onDecided()
      void queryClient.invalidateQueries({ queryKey: ['confettura-families'] })
      toast.success(
        accept
          ? `«${proposal.title}» è ora in scaletta.`
          : `«${proposal.title}» rifiutata.`,
      )
      setDecision(null)
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : 'Operazione non riuscita.'),
  })

  if (proposals.length === 0) return null
  return (
    <section aria-labelledby="proposals-title" className="scroll-mt-6" id="workspace-proposals">
      <Card className="border-dashed border-sky-500/60">
        <CardHeader>
          <CardTitle className="flex items-center gap-2" id="proposals-title">
            <Lightbulb className="size-4 text-sky-600 dark:text-sky-400" />
            Canzoni proposte
            <span className="rounded-full bg-sky-500/15 px-2 py-0.5 text-xs font-medium text-sky-700 dark:text-sky-300">
              {proposals.length}
            </span>
          </CardTitle>
          <CardDescription>
            Gli utenti le vedono come proposte. Accettandole entrano in fondo alla scaletta con le
            loro candidature; rifiutandole spariscono e le candidature vengono cancellate.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {proposals.map((proposal) => (
            <div className="rounded-lg border p-4" key={proposal.id}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="flex items-center gap-2 font-semibold">
                    {proposal.title}
                    {unreadSongIds.has(proposal.id) ? (
                      <button
                        className="rounded-full bg-sky-500 px-2 py-0.5 text-[11px] font-medium text-white"
                        onClick={() => onMarkRead(proposal.id)}
                        title="Segna come vista"
                        type="button"
                      >
                        Nuova
                      </button>
                    ) : null}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    di {proposal.proposed_by ?? '—'} · {timeAgo(proposal.created_at)}
                  </p>
                </div>
                <div className="flex gap-2">
                  <Button
                    disabled={decide.isPending}
                    onClick={() => {
                      setReason('')
                      setDecision({ proposal, accept: false })
                    }}
                    size="sm"
                    variant="outline"
                  >
                    <X />
                    Rifiuta
                  </Button>
                  <Button
                    disabled={decide.isPending}
                    onClick={() => setDecision({ proposal, accept: true })}
                    size="sm"
                  >
                    <Check />
                    Accetta
                  </Button>
                </div>
              </div>
              {proposal.link ? (
                <a
                  className="mt-2 inline-flex max-w-full items-center gap-1 text-sm break-all text-primary underline-offset-4 hover:underline"
                  href={proposal.link}
                  rel="noreferrer"
                  target="_blank"
                >
                  <ExternalLink className="size-3.5 shrink-0" />
                  {proposal.link}
                </a>
              ) : null}
              {proposal.public_notes ? (
                <p className="mt-1 text-sm text-muted-foreground">{proposal.public_notes}</p>
              ) : null}
              {proposal.fans.length > 0 || proposal.voter_notes.length > 0 ? (
                <div className="mt-3">
                  <VoterWishes fans={proposal.fans} notes={proposal.voter_notes} />
                </div>
              ) : null}
              {proposal.slots.length > 0 ? (
                <ul className="mt-3 grid gap-1.5 text-sm sm:grid-cols-2">
                  {proposal.slots.map((slot) => (
                    <li className="flex flex-wrap items-center gap-1.5" key={slot.id}>
                      <span className="text-muted-foreground">{slot.display_name}:</span>
                      {slot.candidates.length ? (
                        slot.candidates.map((name) => (
                          <span
                            className="rounded-full border px-2 py-0.5 text-xs"
                            key={name}
                          >
                            {name}
                          </span>
                        ))
                      ) : (
                        <span className="text-xs text-muted-foreground">nessuno</span>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-xs text-muted-foreground">Nessuno strumento indicato.</p>
              )}
            </div>
          ))}
        </CardContent>
      </Card>

      <AlertDialog
        onOpenChange={(open) => {
          if (!open && !decide.isPending) setDecision(null)
        }}
        open={decision !== null}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {decision?.accept ? 'Accettare' : 'Rifiutare'} «{decision?.proposal.title}»?
            </AlertDialogTitle>
            <AlertDialogDescription>
              {decision?.accept
                ? 'Diventa un brano ufficiale in fondo alla scaletta, con le candidature già raccolte. Titolo e strumenti si correggono dopo, come per ogni brano.'
                : 'Sparisce per gli utenti (resta nello storico «rifiutata») e tutte le sue candidature vengono cancellate.'}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {decision && !decision.accept ? (
            <div className="space-y-1.5">
              <Label htmlFor="reject-reason">Perché la rifiuti? (facoltativo)</Label>
              <textarea
                className="min-h-20 w-full rounded-md border border-input bg-transparent px-3 py-2 text-base shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 sm:text-sm dark:bg-input/30"
                disabled={decide.isPending}
                id="reject-reason"
                maxLength={REASON_MAX}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Es. ne abbiamo già una molto simile"
                value={reason}
              />
              <p className="text-xs text-muted-foreground">
                Lo leggono tutti gli utenti, accanto a «Rifiutata».
              </p>
            </div>
          ) : null}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={decide.isPending}>Annulla</AlertDialogCancel>
            <AlertDialogAction
              className={decision?.accept ? undefined : 'bg-destructive text-white hover:bg-destructive/90'}
              disabled={decide.isPending}
              onClick={(event) => {
                event.preventDefault()
                if (decision) decide.mutate(decision)
              }}
            >
              {decide.isPending ? 'Attendi…' : decision?.accept ? 'Accetta' : 'Rifiuta'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}
