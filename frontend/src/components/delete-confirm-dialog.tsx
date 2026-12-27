import { useMutation, useQuery } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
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
import { ApiError, apiFetch } from '@/lib/api'
import type { components } from '@/lib/api-types'

type DeleteImpact = components['schemas']['WorkspaceDeleteImpactRead']

export type DeleteTarget =
  | { kind: 'song'; id: number; title: string }
  | { kind: 'slot'; id: number; title: string; songTitle: string }

function getErrorMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : 'Non è stato possibile completare la richiesta.'
}

// Conferma di cancellazione definitiva di un brano o di uno slot, con il
// riepilogo di cosa si perde (usata in pagina di lavoro e Struttura).
function impactLines(impact: DeleteImpact, kind: DeleteTarget['kind']): string[] {
  const plural = (count: number, one: string, many: string) =>
    `${count} ${count === 1 ? one : many}`
  const lines: string[] = []
  if (kind === 'song' && impact.slots > 0) {
    lines.push(plural(impact.slots, 'slot di strumento', 'slot di strumento'))
  }
  if (impact.applications > 0) {
    lines.push(plural(impact.applications, 'candidatura/proposta', 'candidature/proposte'))
  }
  if (impact.assignments > 0) {
    lines.push(plural(impact.assignments, 'assegnazione', 'assegnazioni'))
  }
  if (impact.notes > 0) {
    lines.push(plural(impact.notes, 'nota dei musicisti', 'note dei musicisti'))
  }
  if (impact.preferences > 0) {
    lines.push(plural(impact.preferences, 'preferenza admin', 'preferenze admin'))
  }
  return lines
}

export function DeleteConfirmDialog({
  target,
  onClose,
  onDeleted,
}: {
  target: DeleteTarget | null
  onClose: () => void
  onDeleted: () => Promise<void> | void
}) {
  const path = target ? `/api/${target.kind === 'song' ? 'songs' : 'slots'}/${target.id}` : ''
  const impact = useQuery({
    queryKey: ['delete-impact', target?.kind, target?.id],
    queryFn: async (): Promise<DeleteImpact> =>
      (await apiFetch(`${path}/delete-impact`)).json() as Promise<DeleteImpact>,
    enabled: target !== null,
    gcTime: 0,
    staleTime: 0,
  })
  const remove = useMutation({
    mutationFn: async () => {
      await apiFetch(path, { method: 'DELETE' })
    },
    onSuccess: async () => {
      await onDeleted()
      toast.success(target?.kind === 'song' ? 'Brano cancellato.' : 'Slot cancellato.')
      onClose()
    },
    onError: (error) => toast.error(getErrorMessage(error)),
  })
  const lines = impact.data && target ? impactLines(impact.data, target.kind) : []

  return (
    <AlertDialog
      onOpenChange={(open) => {
        if (!open && !remove.isPending) onClose()
      }}
      open={target !== null}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            {target?.kind === 'song'
              ? `Cancellare il brano “${target.title}”?`
              : `Cancellare lo slot “${target?.title}”?`}
          </AlertDialogTitle>
          <AlertDialogDescription asChild>
            <div className="space-y-3">
              {target?.kind === 'slot' && (
                <p>
                  Dal brano <strong className="text-foreground">{target.songTitle}</strong>.
                </p>
              )}
              {impact.isPending ? (
                <p>Controllo cosa verrebbe cancellato…</p>
              ) : impact.isError ? (
                <p className="text-destructive">{getErrorMessage(impact.error)}</p>
              ) : lines.length > 0 ? (
                <div>
                  <p>Verranno cancellati anche:</p>
                  <ul className="mt-1 list-disc pl-5 text-foreground">
                    {lines.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                </div>
              ) : (
                <p>Non ci sono candidature, assegnazioni o note collegate.</p>
              )}
              <p className="font-medium text-destructive">
                L’operazione è definitiva e non si può annullare. Anche le
                operazioni precedenti non saranno più annullabili.
              </p>
            </div>
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={remove.isPending}>Annulla</AlertDialogCancel>
          <AlertDialogAction
            disabled={remove.isPending || !impact.isSuccess}
            onClick={(event) => {
              event.preventDefault()
              remove.mutate()
            }}
            variant="destructive"
          >
            <Trash2 aria-hidden="true" />
            {remove.isPending ? 'Cancello…' : 'Cancella definitivamente'}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
