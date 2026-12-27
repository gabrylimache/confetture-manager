import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  FileUp,
  ListChecks,
  SquareCheckBig,
  Trash2,
  X,
} from 'lucide-react'
import { type ChangeEvent, type FormEvent, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import {
  DeleteConfirmDialog,
  type DeleteTarget,
} from '@/components/delete-confirm-dialog'
import { NotificationBell } from '@/components/notification-bell'
import { SlotBuilder } from '@/components/slot-builder'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ApiError, apiFetch } from '@/lib/api'
import type { components } from '@/lib/api-types'
import type { SlotDraft } from '@/lib/slot-presets'

type FormStructure = components['schemas']['FormStructure']
type FormItem = components['schemas']['FormItem']
type StructureState = components['schemas']['StructureStateRead']
type StructureImport = components['schemas']['StructureImport']
type ManualSongCreate = components['schemas']['ManualSongCreate']
type Confettura =
  components['schemas']['ConfetturaRead']

function isFormItem(value: unknown): value is FormItem {
  if (typeof value !== 'object' || value === null) return false
  const item = value as Record<string, unknown>
  return (
    typeof item.item_id === 'string' &&
    typeof item.index === 'number' &&
    typeof item.title === 'string' &&
    typeof item.help_text === 'string' &&
    typeof item.type === 'string' &&
    Array.isArray(item.choices) &&
    item.choices.every((choice) => typeof choice === 'string') &&
    typeof item.has_other === 'boolean'
  )
}

function isFormStructure(value: unknown): value is FormStructure {
  if (typeof value !== 'object' || value === null) return false
  const structure = value as Record<string, unknown>
  return (
    structure.schema_version === 1 &&
    typeof structure.exported_at === 'string' &&
    typeof structure.form_id === 'string' &&
    typeof structure.form_title === 'string' &&
    Array.isArray(structure.items) &&
    structure.items.every(isFormItem)
  )
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback
}

export function ConfetturaStructurePage() {
  const params = useParams()
  const confetturaId = Number(params.id)
  const isValidId = Number.isInteger(confetturaId) && confetturaId > 0
  const queryClient = useQueryClient()
  const [structure, setStructure] = useState<FormStructure | null>(null)
  const [selectedItemIds, setSelectedItemIds] = useState<string[]>([])
  const [fileError, setFileError] = useState<string | null>(null)
  const [manualTitle, setManualTitle] = useState('')
  const [manualNotes, setManualNotes] = useState('')
  const [manualSlots, setManualSlots] = useState<SlotDraft[]>([])
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null)

  const confettura = useQuery({
    queryKey: ['confettura', confetturaId],
    enabled: isValidId,
    queryFn: async () => {
      const response = await apiFetch(`/api/confetture/${confetturaId}`)
      return (await response.json()) as Confettura
    },
  })
  const state = useQuery({
    queryKey: ['confettura-structure', confetturaId],
    enabled: isValidId,
    queryFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/structure`,
      )
      return (await response.json()) as StructureState
    },
  })
  const importStructure = useMutation({
    mutationFn: async (payload: StructureImport) => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/form/structure`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
      )
      return (await response.json()) as StructureState
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ['confettura-structure', confetturaId],
      })
      setStructure(null)
      setSelectedItemIds([])
      setFileError(null)
      toast.success('Struttura importata.')
    },
  })
  const createManualSong = useMutation({
    mutationFn: async (payload: ManualSongCreate) => {
      await apiFetch(
        `/api/confetture/${confetturaId}/structure/manual-song`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
      )
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ['confettura-structure', confetturaId],
      })
      setManualTitle('')
      setManualNotes('')
      setManualSlots([])
      toast.success('Brano creato.')
    },
  })

  async function selectFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    setStructure(null)
    setSelectedItemIds([])
    setFileError(null)
    if (!file) return
    try {
      const parsed: unknown = JSON.parse(await file.text())
      if (!isFormStructure(parsed)) {
        setFileError(
          'Il file non corrisponde al formato atteso per la struttura del Form.',
        )
        return
      }
      setStructure(parsed)
    } catch {
      setFileError('Il file non contiene JSON valido.')
    }
  }

  function toggleItem(itemId: string) {
    setSelectedItemIds((current) =>
      current.includes(itemId)
        ? current.filter((id) => id !== itemId)
        : [...current, itemId],
    )
  }

  function submitStructure(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!structure || selectedItemIds.length === 0) return
    importStructure.mutate({ structure, selected_item_ids: selectedItemIds })
  }

  function submitManualSong(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    createManualSong.mutate({
      title: manualTitle.trim(),
      notes: manualNotes.trim(),
      tonality: null,
      public_notes: '',
      slots: manualSlots
        .filter((slot) => slot.display_name.trim())
        .map((slot) => ({
          display_name: slot.display_name.trim(),
          family: slot.family,
          is_required: slot.is_required,
        })),
    })
  }

  if (!isValidId) {
    return <MessageCard message="Confettura non valida." />
  }
  if (confettura.isPending || state.isPending) {
    return <main className="p-8 text-sm text-muted-foreground">Caricamento…</main>
  }
  if (confettura.error || state.error || !confettura.data || !state.data) {
    const error = confettura.error ?? state.error
    return (
      <main className="mx-auto max-w-3xl p-6">
        <MessageCard
          message={errorMessage(error, 'Impossibile caricare la struttura.')}
        />
      </main>
    )
  }

  const checkboxItems =
    structure?.items.filter(
      (item) => item.type === 'CHECKBOX' && item.choices.length > 0,
    ) ?? []
  const allCheckboxItemsSelected =
    checkboxItems.length > 0 &&
    checkboxItems.every((item) => selectedItemIds.includes(item.item_id))
  const isInitialized = state.data.mode === 'form'

  return (
    <main className="min-h-svh bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-5 sm:px-8">
          <Button asChild variant="ghost">
            <Link to="/admin">
              <ArrowLeft aria-hidden="true" />
              Confetture
            </Link>
          </Button>
          <NotificationBell />
        </div>
      </header>

      <section className="mx-auto max-w-5xl space-y-8 px-5 py-10 sm:px-8">
        <div>
          <p className="text-sm font-medium text-muted-foreground">
            {confettura.data.name}
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">
            Brani e slot
          </h1>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            Importa la struttura esportata dal Form oppure crea brani e slot
            manualmente. La scelta iniziale non può essere sostituita dopo aver
            creato i brani.
          </p>
        </div>

        {state.data.songs.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>Brani della Confettura</CardTitle>
              <CardDescription>
                {state.data.songs.length}{' '}
                {state.data.songs.length === 1 ? 'brano' : 'brani'} ·{' '}
                {state.data.songs.reduce(
                  (total, song) => total + song.slots.length,
                  0,
                )}{' '}
                slot
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="divide-y">
                {state.data.songs.map((song) => (
                  <li className="py-4 first:pt-0 last:pb-0" key={song.id}>
                    <div className="flex items-start justify-between gap-3">
                      <h3 className="font-medium">{song.title}</h3>
                      <Button
                        aria-label={`Cancella ${song.title}`}
                        className="shrink-0 text-destructive hover:bg-destructive/10 hover:text-destructive"
                        onClick={() =>
                          setDeleteTarget({ kind: 'song', id: song.id, title: song.title })
                        }
                        size="icon-sm"
                        title="Cancella brano"
                        type="button"
                        variant="outline"
                      >
                        <Trash2 aria-hidden="true" />
                      </Button>
                    </div>
                    {song.admin_notes && (
                      <p className="mt-1 text-sm text-muted-foreground">
                        {song.admin_notes}
                      </p>
                    )}
                    <ul className="mt-2 flex flex-wrap gap-2">
                      {song.slots.map((slot) => (
                        <li
                          className="inline-flex items-center gap-1 rounded-full bg-muted py-1 pr-1 pl-2.5 text-xs"
                          key={slot.id}
                        >
                          {slot.display_name}
                          {!slot.is_required && ' · facoltativo'}
                          <button
                            aria-label={`Cancella lo slot ${slot.display_name} di ${song.title}`}
                            className="grid size-4 place-items-center rounded-full text-muted-foreground transition hover:bg-destructive/15 hover:text-destructive"
                            onClick={() =>
                              setDeleteTarget({
                                kind: 'slot',
                                id: slot.id,
                                title: slot.display_name,
                                songTitle: song.title,
                              })
                            }
                            title="Cancella slot"
                            type="button"
                          >
                            <X aria-hidden="true" className="size-3" />
                          </button>
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}

        <DeleteConfirmDialog
          onClose={() => setDeleteTarget(null)}
          onDeleted={async () => {
            await Promise.all([
              queryClient.invalidateQueries({
                queryKey: ['confettura-structure', confetturaId],
              }),
              queryClient.invalidateQueries({
                queryKey: ['confettura-workspace', confetturaId],
              }),
              queryClient.invalidateQueries({
                queryKey: ['confettura-families', confetturaId],
              }),
            ])
          }}
          target={deleteTarget}
        />

        {state.data.songs.length > 0 && (
          <Button asChild>
            <Link to={`/admin/confetture/${confetturaId}/families`}>
              <ListChecks aria-hidden="true" />
              Rivedi famiglie e slot
            </Link>
          </Button>
        )}

        {state.data.mode !== 'form' && (
          <>
            {state.data.mode === 'empty' && (
              <Card>
                <CardHeader>
                  <CardTitle>Importa la struttura del Form</CardTitle>
                  <CardDescription>
                    Carica il JSON esportato dallo script Apps Script e scegli
                    quali domande checkbox rappresentano brani.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="space-y-4">
                    <div className="space-y-2">
                      <Label htmlFor="structure-file">File JSON</Label>
                      <Input
                        accept="application/json,.json"
                        id="structure-file"
                        onChange={selectFile}
                        type="file"
                      />
                    </div>
                    {fileError && (
                      <p className="text-sm text-destructive" role="alert">
                        {fileError}
                      </p>
                    )}
                    {structure && (
                      <form className="space-y-4" onSubmit={submitStructure}>
                        <div>
                          <h3 className="font-medium">{structure.form_title}</h3>
                          <p className="text-sm text-muted-foreground">
                            {checkboxItems.length} domande checkbox
                            selezionabili
                          </p>
                        </div>
                        {checkboxItems.length === 0 ? (
                          <p className="text-sm text-destructive">
                            Il Form non contiene domande checkbox con opzioni.
                          </p>
                        ) : (
                          <>
                            <div className="flex flex-wrap items-center justify-between gap-3">
                              <p className="text-sm text-muted-foreground">
                                Selezionate {selectedItemIds.length} di{' '}
                                {checkboxItems.length} domande checkbox
                              </p>
                              <Button
                                onClick={() =>
                                  setSelectedItemIds(
                                    allCheckboxItemsSelected
                                      ? []
                                      : checkboxItems.map(
                                          (item) => item.item_id,
                                        ),
                                  )
                                }
                                type="button"
                                variant="outline"
                              >
                                <SquareCheckBig aria-hidden="true" />
                                {allCheckboxItemsSelected
                                  ? 'Deseleziona tutto'
                                  : 'Seleziona tutto'}
                              </Button>
                            </div>
                            <fieldset className="max-h-80 space-y-2 overflow-y-auto rounded-lg border p-4">
                              <legend className="px-1 text-sm font-medium">
                                Seleziona le domande-brano
                              </legend>
                              {checkboxItems.map((item) => (
                                <label
                                  className="flex cursor-pointer items-start gap-3 rounded-md p-2 hover:bg-muted/70"
                                  key={item.item_id}
                                >
                                  <input
                                    checked={selectedItemIds.includes(
                                      item.item_id,
                                    )}
                                    className="mt-1 size-4 accent-primary"
                                    onChange={() => toggleItem(item.item_id)}
                                    type="checkbox"
                                  />
                                  <span className="min-w-0">
                                    <span className="block text-sm font-medium">
                                      {item.title}
                                    </span>
                                    <span className="block text-xs text-muted-foreground">
                                      {item.choices.length} opzioni ·{' '}
                                      {item.choices.slice(0, 4).join(', ')}
                                      {item.choices.length > 4 ? '…' : ''}
                                    </span>
                                  </span>
                                </label>
                              ))}
                            </fieldset>
                          </>
                        )}
                        {importStructure.error && (
                          <p className="text-sm text-destructive" role="alert">
                            {errorMessage(
                              importStructure.error,
                              'Importazione della struttura non riuscita.',
                            )}
                          </p>
                        )}
                        <Button
                          disabled={
                            importStructure.isPending ||
                            selectedItemIds.length === 0
                          }
                          type="submit"
                        >
                          <FileUp aria-hidden="true" />
                          {importStructure.isPending
                            ? 'Importazione…'
                            : `Crea ${selectedItemIds.length} brani e relativi slot`}
                        </Button>
                      </form>
                    )}
                  </div>
                </CardContent>
              </Card>
            )}

            <Card>
              <CardHeader>
                <CardTitle>
                  {state.data.mode === 'manual'
                    ? 'Aggiungi un brano manualmente'
                    : 'Crea brani manualmente'}
                </CardTitle>
                <CardDescription>
                  Inserisci titolo, note amministrative e gli slot, partendo dagli
                  strumenti suggeriti. Per ogni slot scegli se è obbligatorio e
                  l’ordine nel brano; vocalità e famiglie si rivedono nella tabella
                  successiva.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form className="space-y-6" onSubmit={submitManualSong}>
                  <div className="space-y-2">
                    <Label htmlFor="manual-song-title">Titolo</Label>
                    <Input
                      id="manual-song-title"
                      maxLength={2000}
                      onChange={(event) => setManualTitle(event.target.value)}
                      required
                      value={manualTitle}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="manual-song-notes">
                      Note amministrative
                    </Label>
                    <textarea
                      className="flex min-h-24 w-full rounded-lg border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
                      id="manual-song-notes"
                      maxLength={10000}
                      onChange={(event) => setManualNotes(event.target.value)}
                      value={manualNotes}
                    />
                  </div>
                  <fieldset className="space-y-3">
                    <legend className="text-sm font-medium">Slot</legend>
                    <SlotBuilder
                      idPrefix="manual-slot"
                      onChange={setManualSlots}
                      rows={manualSlots}
                    />
                  </fieldset>
                  {createManualSong.error && (
                    <p className="text-sm text-destructive" role="alert">
                      {errorMessage(
                        createManualSong.error,
                        'Creazione del brano non riuscita.',
                      )}
                    </p>
                  )}
                  <Button disabled={createManualSong.isPending} type="submit">
                    {createManualSong.isPending
                      ? 'Creazione…'
                      : 'Crea brano'}
                  </Button>
                </form>
              </CardContent>
            </Card>
          </>
        )}

        {isInitialized && (
          <p className="text-sm text-muted-foreground">
            Struttura importata dal Form. Non è possibile sostituirla o
            aggiungere brani manualmente. Rivedi le proposte nella tabella
            Famiglie prima di procedere.
          </p>
        )}
      </section>
    </main>
  )
}

function MessageCard({ message }: { message: string }) {
  const navigate = useNavigate()
  return (
    <Card>
      <CardHeader>
        <CardTitle>Struttura non disponibile</CardTitle>
        <CardDescription>{message}</CardDescription>
      </CardHeader>
      <CardContent>
        <Button onClick={() => navigate('/admin')} variant="outline">
          <ArrowLeft aria-hidden="true" />
          Torna alle Confetture
        </Button>
      </CardContent>
    </Card>
  )
}
