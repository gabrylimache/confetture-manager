import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, FileUp, WandSparkles } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { ApiError, apiFetch } from '@/lib/api'
import type { components } from '@/lib/api-types'

type FamilySlots = components['schemas']['FamilySlotsRead']
type FamilySlot = components['schemas']['FamilySlotRead']
type FamilySlotUpdate = components['schemas']['FamilySlotUpdate']

function getErrorMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : 'Non è stato possibile completare la richiesta.'
}

export function ConfetturaFamiliesPage() {
  const { id } = useParams()
  const confetturaId = Number(id)
  const validId = Number.isInteger(confetturaId) && confetturaId > 0
  const queryClient = useQueryClient()
  const [drafts, setDrafts] = useState<FamilySlotUpdate[]>([])

  const families = useQuery({
    queryKey: ['confettura-families', confetturaId],
    enabled: validId,
    queryFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/families`,
      )
      return (await response.json()) as FamilySlots
    },
  })

  const currentDrafts =
    drafts.length > 0
      ? drafts
      : (families.data?.slots.map(
          ({ id: slotId, family, is_vocal, is_required }) => ({
            id: slotId,
            family,
            is_vocal,
            is_required,
          }),
        ) ?? [])

  const saveFamilies = useMutation({
    mutationFn: async (slots: FamilySlotUpdate[]) => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/families`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ slots }),
        },
      )
      return (await response.json()) as FamilySlots
    },
    onSuccess: async (updated) => {
      queryClient.setQueryData(['confettura-families', confetturaId], updated)
      setDrafts(
        updated.slots.map(({ id: slotId, family, is_vocal, is_required }) => ({
          id: slotId,
          family,
          is_vocal,
          is_required,
        })),
      )
      await queryClient.invalidateQueries({
        queryKey: ['confettura-structure', confetturaId],
      })
      toast.success('Famiglie e slot salvati.')
    },
  })

  function updateDraft(
    slotId: number,
    updates: Partial<Omit<FamilySlotUpdate, 'id'>>,
  ) {
    setDrafts((current) =>
      (current.length > 0
        ? current
        : (families.data?.slots.map(
            ({ id: currentId, family, is_vocal, is_required }) => ({
              id: currentId,
              family,
              is_vocal,
              is_required,
            }),
          ) ?? [])
      ).map((draft) =>
        draft.id === slotId ? { ...draft, ...updates } : draft,
      ),
    )
  }

  function applyProposal(slot: FamilySlot) {
    updateDraft(slot.id, {
      family: slot.suggested_family,
      is_vocal: slot.suggested_is_vocal,
      is_required: slot.suggested_is_required,
    })
  }

  function applyAllProposals() {
    if (!families.data) return
    setDrafts(
      families.data.slots.map((slot) => ({
        id: slot.id,
        family: slot.suggested_family,
        is_vocal: slot.suggested_is_vocal,
        is_required: slot.suggested_is_required,
      })),
    )
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    saveFamilies.mutate(currentDrafts)
  }

  if (!validId) {
    return <FamiliesMessage message="Confettura non valida." />
  }
  if (families.isPending) {
    return <main className="p-8 text-sm text-muted-foreground">Caricamento…</main>
  }
  if (families.error || !families.data) {
    return (
      <main className="mx-auto max-w-5xl p-6">
        <FamiliesMessage
          message={getErrorMessage(families.error)}
          retry={() => void families.refetch()}
        />
      </main>
    )
  }

  return (
    <main className="min-h-svh bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-16 max-w-6xl items-center px-5 sm:px-8">
          <Button asChild variant="ghost">
            <Link to={`/admin/confetture/${confetturaId}/structure`}>
              <ArrowLeft aria-hidden="true" />
              Brani e slot
            </Link>
          </Button>
        </div>
      </header>
      <section className="mx-auto max-w-6xl space-y-6 px-5 py-10 sm:px-8">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm font-medium text-muted-foreground">
              Confettura #{confetturaId}
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">
              Famiglie e slot vocali
            </h1>
            <p className="mt-2 max-w-3xl text-muted-foreground">
              Controlla la proposta automatica per ogni slot. Il nome originale
              resta invariato; puoi correggere famiglia, vocalità e
              obbligatorietà prima di salvare.
            </p>
          </div>
          {families.data.slots.length > 0 && (
            <div className="flex flex-wrap gap-3">
              <Button
                onClick={applyAllProposals}
                type="button"
                variant="outline"
              >
                <WandSparkles aria-hidden="true" />
                Applica tutte le proposte
              </Button>
              <Button asChild variant="outline">
                <Link to={`/admin/confetture/${confetturaId}/csv`}>
                  <FileUp aria-hidden="true" />
                  Importa risposte CSV
                </Link>
              </Button>
            </div>
          )}
        </div>

        {families.data.slots.length === 0 ? (
          <Card>
            <CardHeader>
              <CardTitle>Nessuno slot da rivedere</CardTitle>
              <CardDescription>
                Importa una struttura Form o crea un brano con i relativi slot.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button asChild variant="outline">
                <Link to={`/admin/confetture/${confetturaId}/structure`}>
                  Vai a Brani e slot
                </Link>
              </Button>
            </CardContent>
          </Card>
        ) : (
          <form className="space-y-4" onSubmit={submit}>
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto max-md:px-3">
                  <table className="stack-table w-full md:min-w-[900px] border-collapse text-left text-sm">
                    <thead>
                      <tr className="border-b bg-muted/50 text-muted-foreground">
                        <th className="px-4 py-3 font-medium">Brano</th>
                        <th className="px-4 py-3 font-medium">Nome originale</th>
                        <th className="px-4 py-3 font-medium">Famiglia</th>
                        <th className="px-4 py-3 font-medium">Vocale</th>
                        <th className="px-4 py-3 font-medium">Obbligatorio</th>
                        <th className="px-4 py-3 font-medium">Proposta</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {families.data.slots.map((slot) => {
                        const draft = currentDrafts.find(
                          (item) => item.id === slot.id,
                        )
                        if (!draft) return null
                        return (
                          <tr key={slot.id}>
                            <td className="px-4 py-4 font-medium">
                              {slot.song_title}
                            </td>
                            <td className="max-w-xs whitespace-normal px-4 py-4" data-label="Nome originale">
                              {slot.display_name}
                            </td>
                            <td className="px-4 py-4" data-label="Famiglia">
                              <Input
                                aria-label={`Famiglia per ${slot.display_name} · ${slot.song_title}`}
                                maxLength={100}
                                onChange={(event) =>
                                  updateDraft(slot.id, {
                                    family: event.target.value,
                                  })
                                }
                                required
                                value={draft.family}
                              />
                            </td>
                            <td className="px-4 py-4" data-inline data-label="Vocale">
                              <input
                                aria-label={`Vocale: ${slot.display_name} · ${slot.song_title}`}
                                checked={draft.is_vocal}
                                className="size-4 accent-primary"
                                onChange={(event) =>
                                  updateDraft(slot.id, {
                                    is_vocal: event.target.checked,
                                  })
                                }
                                type="checkbox"
                              />
                            </td>
                            <td className="px-4 py-4" data-inline data-label="Obbligatorio">
                              <input
                                aria-label={`Obbligatorio: ${slot.display_name} · ${slot.song_title}`}
                                checked={draft.is_required}
                                className="size-4 accent-primary"
                                onChange={(event) =>
                                  updateDraft(slot.id, {
                                    is_required: event.target.checked,
                                  })
                                }
                                type="checkbox"
                              />
                            </td>
                            <td className="px-4 py-4" data-label="Proposta">
                              <div className="space-y-2">
                                <p className="text-xs text-muted-foreground">
                                  {slot.suggested_family}
                                  {slot.suggested_is_vocal ? ' · vocale' : ''}
                                  {!slot.suggested_is_required
                                    ? ' · facoltativo'
                                    : ''}
                                </p>
                                <Button
                                  onClick={() => applyProposal(slot)}
                                  size="sm"
                                  type="button"
                                  variant="outline"
                                >
                                  Applica
                                </Button>
                              </div>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
            {saveFamilies.error && (
              <p className="text-sm text-destructive" role="alert">
                {getErrorMessage(saveFamilies.error)}
              </p>
            )}
            <div className="flex flex-wrap gap-3">
              <Button disabled={saveFamilies.isPending} type="submit">
                {saveFamilies.isPending ? 'Salvataggio…' : 'Salva e conferma'}
              </Button>
              <Button asChild type="button" variant="outline">
                <Link to={`/admin/confetture/${confetturaId}/structure`}>
                  Annulla
                </Link>
              </Button>
            </div>
          </form>
        )}
      </section>
    </main>
  )
}

function FamiliesMessage({
  message,
  retry,
}: {
  message: string
  retry?: () => void
}) {
  const navigate = useNavigate()
  return (
    <Card>
      <CardHeader>
        <CardTitle>Famiglie non disponibili</CardTitle>
        <CardDescription>{message}</CardDescription>
      </CardHeader>
      <CardContent className="flex gap-3">
        {retry && (
          <Button onClick={retry} variant="outline">
            Riprova
          </Button>
        )}
        <Button onClick={() => navigate('/admin')} variant="outline">
          <ArrowLeft aria-hidden="true" />
          Torna alle Confetture
        </Button>
      </CardContent>
    </Card>
  )
}
