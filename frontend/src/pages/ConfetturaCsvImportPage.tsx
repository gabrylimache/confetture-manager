import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, FileUp, RotateCcw, ShieldCheck } from 'lucide-react'
import { type ChangeEvent, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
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
import { Label } from '@/components/ui/label'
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

type CsvPreview = components['schemas']['CsvPreviewRead']
type CsvColumnRole = components['schemas']['CsvColumnRole']
type CsvColumnMapping = components['schemas']['CsvColumnMapping']
type CsvValidation = components['schemas']['CsvValidationRead']
type CsvMappingSubmit = components['schemas']['CsvMappingSubmit']
type StructureState = components['schemas']['StructureStateRead']

const roles: { value: CsvColumnRole; label: string }[] = [
  { value: 'name', label: 'Nome musicista' },
  { value: 'email', label: 'E-mail' },
  { value: 'declared_instruments', label: 'Strumenti dichiarati' },
  { value: 'general_comment', label: 'Commento generale' },
  { value: 'song', label: 'Brano' },
  { value: 'ignore', label: 'Ignora' },
]

function errorMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : 'Non è stato possibile completare la richiesta.'
}

function mappingFromPreview(preview: CsvPreview): CsvColumnMapping[] {
  const savedByIndex = new Map(
    (preview.mapping ?? []).map((mapping) => [mapping.column_index, mapping]),
  )
  return preview.columns.map((column) => {
    const saved = savedByIndex.get(column.column_index)
    return (
      saved ?? {
        column_index: column.column_index,
        role: column.suggested_role,
        header_text: column.header,
        song_id: column.suggested_song_id,
      }
    )
  })
}

export function ConfetturaCsvImportPage() {
  const { id } = useParams()
  const confetturaId = Number(id)
  const validId = Number.isInteger(confetturaId) && confetturaId > 0
  const queryClient = useQueryClient()
  const [filename, setFilename] = useState('')
  const [fileError, setFileError] = useState<string | null>(null)
  const [mappingOverrides, setMappingOverrides] = useState<
    Record<number, CsvColumnMapping>
  >({})
  const [acceptedRepairs, setAcceptedRepairs] = useState<
    Record<string, boolean>
  >({})
  const [cellEditOverrides, setCellEditOverrides] = useState<
    Record<string, string>
  >({})
  const [validation, setValidation] = useState<CsvValidation | null>(null)
  const [resetOpen, setResetOpen] = useState(false)

  const preview = useQuery({
    queryKey: ['confettura-csv', confetturaId],
    enabled: validId,
    queryFn: async () => {
      const response = await apiFetch(`/api/confetture/${confetturaId}/csv`)
      return (await response.json()) as CsvPreview
    },
  })
  const structure = useQuery({
    queryKey: ['confettura-structure', confetturaId],
    enabled: validId,
    queryFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/structure`,
      )
      return (await response.json()) as StructureState
    },
  })

  const upload = useMutation({
    mutationFn: async (file: File) => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/csv/preview?filename=${encodeURIComponent(file.name)}`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'text/csv; charset=utf-8' },
          body: await file.arrayBuffer(),
        },
      )
      return (await response.json()) as CsvPreview
    },
    onSuccess: (result) => {
      queryClient.setQueryData(['confettura-csv', confetturaId], result)
      setMappingOverrides({})
      setAcceptedRepairs({})
      setCellEditOverrides({})
      setValidation(null)
      toast.success('CSV caricato e pronto per il mapping.')
    },
    onError: (error) => setFileError(errorMessage(error)),
  })
  const validate = useMutation({
    mutationFn: async (payload: CsvMappingSubmit) => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/csv/validate`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
      )
      return (await response.json()) as CsvValidation
    },
    onSuccess: async (result) => {
      setValidation(result)
      await queryClient.invalidateQueries({
        queryKey: ['confettura-csv', confetturaId],
      })
      if (result.valid) toast.success('CSV validato. Puoi approvare l’importazione.')
    },
  })
  const approve = useMutation({
    mutationFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/csv/import`,
        { method: 'POST' },
      )
      return (await response.json()) as components['schemas']['CsvImportRead']
    },
    onSuccess: async (result) => {
      setValidation(null)
      await queryClient.invalidateQueries({
        queryKey: ['confettura-csv', confetturaId],
      })
      toast.success(
        `Importati ${result.musician_count} musicisti e ${result.application_count} candidature.`,
      )
    },
  })
  const reset = useMutation({
    mutationFn: async () => {
      const response = await apiFetch(
        `/api/confetture/${confetturaId}/csv/reset`,
        { method: 'POST' },
      )
      return (await response.json()) as components['schemas']['CsvResetRead']
    },
    onSuccess: async (result) => {
      setResetOpen(false)
      setMappingOverrides({})
      setAcceptedRepairs({})
      setCellEditOverrides({})
      setValidation(null)
      await queryClient.invalidateQueries({
        queryKey: ['confettura-csv', confetturaId],
      })
      toast.success(
        `Importazione ripristinata. Rimossi ${result.deleted_musician_count} musicisti importati dal CSV.`,
      )
    },
  })

  const currentPreview = preview.data
  const mappings = currentPreview
    ? mappingFromPreview(currentPreview).map(
        (mapping) =>
          mappingOverrides[mapping.column_index] ?? mapping,
      )
    : []
  const songs = structure.data?.songs ?? []
  const isImported = currentPreview?.imported ?? false
  const isBusy =
    upload.isPending ||
    validate.isPending ||
    approve.isPending ||
    reset.isPending

  function updateMapping(
    index: number,
    updates: Partial<CsvColumnMapping>,
  ) {
    const existing = mappings.find((mapping) => mapping.column_index === index)
    if (!existing) return
    setMappingOverrides((current) => ({
      ...current,
      [index]: { ...existing, ...updates },
    }))
    setValidation(null)
  }

  function submitValidation() {
    if (!currentPreview) return
    const cellEdits = new Map(
      currentPreview.cell_edits.map((edit) => [
        `${edit.row_number}:${edit.column_index}`,
        edit,
      ]),
    )
    for (const [key, value] of Object.entries(cellEditOverrides)) {
      const [row_number, column_index] = key.split(':').map(Number)
      cellEdits.set(key, { row_number, column_index, value })
    }
    const payload: CsvMappingSubmit = {
      columns: mappings,
      cell_edits: [...cellEdits.values()],
      accepted_cell_repairs: currentPreview.cell_repairs
        .filter(({ row_number, column_index, accepted }) => {
          const key = `${row_number}:${column_index}`
          return (
            !Object.hasOwn(cellEditOverrides, key) &&
            !currentPreview.cell_edits.some(
              (edit) => `${edit.row_number}:${edit.column_index}` === key,
            ) &&
            (acceptedRepairs[key] ?? accepted)
          )
        })
        .map(({ row_number, column_index, proposed }) => ({
          row_number,
          column_index,
          accepted_value: proposed,
        })),
    }
    validate.mutate(payload)
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    setFileError(null)
    setValidation(null)
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setFileError('Seleziona un file con estensione .csv.')
      return
    }
    setFilename(file.name)
    upload.mutate(file)
    event.target.value = ''
  }

  if (!validId) return <CsvMessage message="Confettura non valida." />
  if (preview.isPending || structure.isPending) {
    return <main className="p-8 text-sm text-muted-foreground">Caricamento…</main>
  }
  if (preview.error || structure.error || !currentPreview || !structure.data) {
    return (
      <main className="mx-auto max-w-5xl p-6">
        <CsvMessage
          message={errorMessage(preview.error ?? structure.error)}
          retry={() => {
            void preview.refetch()
            void structure.refetch()
          }}
        />
      </main>
    )
  }

  return (
    <main className="min-h-svh bg-muted/30">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-16 max-w-6xl items-center px-5 sm:px-8">
          <Button asChild variant="ghost">
            <Link to={`/admin/confetture/${confetturaId}/families`}>
              <ArrowLeft aria-hidden="true" />
              Famiglie e slot
            </Link>
          </Button>
        </div>
      </header>
      <section className="mx-auto max-w-6xl space-y-6 px-5 py-10 sm:px-8">
        <div>
          <p className="text-sm font-medium text-muted-foreground">
            Confettura #{confetturaId}
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">
            Importa le risposte CSV
          </h1>
          <p className="mt-2 max-w-3xl text-muted-foreground">
            Carica un solo CSV, assegna un ruolo a ogni colonna e controlla
            l’anteprima e gli errori prima di importare i dati.
          </p>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>File delle risposte</CardTitle>
            <CardDescription>
              Il file originale viene conservato nel database insieme al suo
              hash SHA-256. Un CSV attivo non può essere sostituito.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {currentPreview.filename ? (
              <div className="space-y-1 text-sm">
                <p className="font-medium">{currentPreview.filename}</p>
                <p className="break-all text-muted-foreground">
                  SHA-256: {currentPreview.sha256}
                </p>
                <p className="text-muted-foreground">
                  {currentPreview.row_count} righe di risposta
                </p>
                <Button
                  disabled={isBusy}
                  onClick={() => setResetOpen(true)}
                  type="button"
                  variant="destructive"
                >
                  <RotateCcw aria-hidden="true" />
                  Ripristina importazione
                </Button>
              </div>
            ) : (
              <div className="space-y-2">
                <Label htmlFor="csv-file">File CSV (UTF-8)</Label>
                <Input
                  accept=".csv,text/csv"
                  disabled={isImported || upload.isPending || songs.length === 0}
                  id="csv-file"
                  onChange={handleFile}
                  type="file"
                />
                {songs.length === 0 && (
                  <p className="text-sm text-muted-foreground">
                    Prima importa o crea i brani e i relativi slot.
                  </p>
                )}
                {filename && (
                  <p className="text-sm text-muted-foreground">{filename}</p>
                )}
              </div>
            )}
            {fileError && (
              <p className="text-sm text-destructive" role="alert">
                {fileError}
              </p>
            )}
            {upload.error && !fileError && (
              <p className="text-sm text-destructive" role="alert">
                {errorMessage(upload.error)}
              </p>
            )}
            {isImported && (
              <p className="rounded-md border border-primary/30 bg-primary/5 p-3 text-sm">
                Importazione completata. Il CSV e i dati importati sono in sola
                lettura.
              </p>
            )}
          </CardContent>
        </Card>

        {currentPreview.filename && !isImported && (
          <>
            <Card>
              <CardHeader>
                <CardTitle>Mapping a ruoli</CardTitle>
                <CardDescription>
                  Le colonne non vengono interpretate in base alla posizione.
                  Associa ogni colonna al ruolo corretto; per ogni ruolo Brano
                  seleziona il brano corrispondente.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="overflow-x-auto">
                  <table className="stack-table w-full md:min-w-[850px] border-collapse text-left text-sm">
                    <thead>
                      <tr className="border-b bg-muted/50 text-muted-foreground">
                        <th className="px-3 py-3 font-medium">Colonna</th>
                        <th className="px-3 py-3 font-medium">Intestazione</th>
                        <th className="px-3 py-3 font-medium">Ruolo</th>
                        <th className="px-3 py-3 font-medium">Brano</th>
                        <th className="px-3 py-3 font-medium">Esempio</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {currentPreview.columns.map((column) => {
                        const mapping = mappings[column.column_index]
                        const hasRepair = Boolean(column.repair_suggestion)
                        const headerConfirmed =
                          mapping?.header_text !== column.header
                        return (
                          <tr key={column.column_index}>
                            <td className="px-3 py-4">
                              {column.column_index + 1}
                            </td>
                            <td data-label="Intestazione" className="min-w-64 space-y-2 px-3 py-4">
                              <Input
                                aria-label={`Intestazione CSV ${column.column_index + 1}`}
                                disabled={isBusy}
                                onChange={(event) =>
                                  updateMapping(column.column_index, {
                                    header_text: event.target.value,
                                  })
                                }
                                value={mapping?.header_text ?? column.header}
                              />
                              {hasRepair && (
                                <label className="flex cursor-pointer items-start gap-2 text-xs text-muted-foreground">
                                  <input
                                    checked={headerConfirmed}
                                    className="mt-0.5 size-4 accent-primary"
                                    disabled={isBusy}
                                    onChange={(event) =>
                                      updateMapping(column.column_index, {
                                        header_text: event.target.checked
                                          ? column.repair_suggestion ?? column.header
                                          : column.header,
                                      })
                                    }
                                    type="checkbox"
                                  />
                                  <span>
                                    Confermo la correzione proposta:{' '}
                                    <strong className="font-medium text-foreground">
                                      {column.repair_suggestion}
                                    </strong>
                                  </span>
                                </label>
                              )}
                            </td>
                            <td data-label="Ruolo" className="px-3 py-4">
                              <select
                                aria-label={`Ruolo colonna ${column.column_index + 1}`}
                                className="h-9 w-full rounded-md border bg-background px-3"
                                disabled={isBusy}
                                onChange={(event) => {
                                  const role = event.target.value as CsvColumnRole
                                  updateMapping(column.column_index, {
                                    role,
                                    song_id:
                                      role === 'song'
                                        ? column.suggested_song_id
                                        : null,
                                  })
                                }}
                                value={mapping?.role ?? ''}
                              >
                                <option value="" disabled>
                                  Seleziona un ruolo
                                </option>
                                {roles.map((role) => (
                                  <option key={role.value} value={role.value}>
                                    {role.label}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td data-label="Brano" className="px-3 py-4">
                              {mapping?.role === 'song' ? (
                                <select
                                  aria-label={`Brano per colonna ${column.column_index + 1}`}
                                  className="h-9 w-full min-w-48 rounded-md border bg-background px-3"
                                  disabled={isBusy}
                                  onChange={(event) =>
                                    updateMapping(column.column_index, {
                                      song_id: Number(event.target.value) || null,
                                    })
                                  }
                                  value={mapping.song_id ?? ''}
                                >
                                  <option value="" disabled>
                                    Seleziona un brano
                                  </option>
                                  {songs.map((song) => (
                                    <option key={song.id} value={song.id}>
                                      {song.title}
                                    </option>
                                  ))}
                                </select>
                              ) : (
                                <span className="text-muted-foreground">—</span>
                              )}
                            </td>
                            <td data-label="Esempio" className="max-w-64 whitespace-normal px-3 py-4 text-muted-foreground">
                              {column.sample_values.find(Boolean) ?? '—'}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>

            {currentPreview.cell_repairs.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle>Testi che sembrano corrotti</CardTitle>
                  <CardDescription>
                    Le proposte non vengono applicate automaticamente.
                    Seleziona solo le celle che vuoi correggere nel CSV di
                    lavoro; il file originale resta invariato.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2">
                  {currentPreview.cell_repairs.map((repair) => {
                    const key = `${repair.row_number}:${repair.column_index}`
                    return (
                      <label
                        className="flex cursor-pointer items-start gap-3 rounded-md border p-3 text-sm"
                        key={key}
                      >
                        <input
                          checked={
                            acceptedRepairs[key] ?? repair.accepted
                          }
                          className="mt-1 size-4 accent-primary"
                          disabled={isBusy}
                          onChange={(event) =>
                            {
                              const checked = event.target.checked
                              setAcceptedRepairs((current) => ({
                                ...current,
                                [key]: checked,
                              }))
                              if (checked) {
                                setCellEditOverrides((current) =>
                                  Object.fromEntries(
                                    Object.entries(current).filter(
                                      ([editedKey]) => editedKey !== key,
                                    ),
                                  ),
                                )
                              }
                            }
                          }
                          type="checkbox"
                        />
                        <span className="min-w-0 space-y-1">
                          <span className="block font-medium">
                            Riga {repair.row_number} · {repair.header}
                          </span>
                          <span className="block break-words text-muted-foreground">
                            {repair.original} → {repair.proposed}
                          </span>
                        </span>
                      </label>
                    )
                  })}
                </CardContent>
              </Card>
            )}

            <Card>
              <CardHeader>
                <CardTitle>Anteprima righe</CardTitle>
                <CardDescription>
                  Tutte le {currentPreview.sample_rows.length} righe di
                  risposta. Modifica i testi nella tabella per correggere il
                  CSV di lavoro; l’originale resta invariato.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[700px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b bg-muted/50">
                        {currentPreview.columns.map((column) => (
                          <th
                            className="max-w-64 whitespace-normal px-3 py-2 font-medium"
                            key={column.column_index}
                          >
                            {column.header}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {currentPreview.sample_rows.map((row, rowIndex) => {
                        const rowNumber = currentPreview.row_numbers[rowIndex]
                        return (
                        <tr key={rowNumber}>
                          {row.map((cell, columnIndex) => (
                            <td
                              className="min-w-44 max-w-64 whitespace-normal px-2 py-2"
                              key={columnIndex}
                            >
                              <Input
                                aria-label={`Riga ${rowNumber}, colonna ${columnIndex + 1}`}
                                disabled={isBusy}
                                onChange={(event) => {
                                  setCellEditOverrides((current) => ({
                                    ...current,
                                    [`${rowNumber}:${columnIndex}`]:
                                      event.target.value,
                                  }))
                                  setAcceptedRepairs((current) => ({
                                    ...current,
                                    [`${rowNumber}:${columnIndex}`]: false,
                                  }))
                                  setValidation(null)
                                }}
                                value={
                                  cellEditOverrides[
                                    `${rowNumber}:${columnIndex}`
                                  ] ??
                                  currentPreview.cell_edits.find(
                                    (edit) =>
                                      edit.row_number === rowNumber &&
                                      edit.column_index === columnIndex,
                                  )?.value ??
                                  cell
                                }
                              />
                            </td>
                          ))}
                        </tr>
                      )})}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>

            {validate.error && (
              <p className="text-sm text-destructive" role="alert">
                {errorMessage(validate.error)}
              </p>
            )}
            {validation && (
              <Card>
                <CardHeader>
                  <CardTitle>
                    {validation.valid
                      ? 'Validazione completata'
                      : 'Correggi gli errori bloccanti'}
                  </CardTitle>
                  <CardDescription>
                    {validation.valid
                      ? `${validation.musician_count} musicisti · ${validation.application_count} candidature`
                      : `${validation.issues.length} problemi da risolvere prima dell’importazione.`}
                  </CardDescription>
                </CardHeader>
                {validation.issues.length > 0 && (
                  <CardContent>
                    <ul className="space-y-2">
                      {validation.issues.map((issue, index) => (
                        <li
                          className="rounded-md border border-destructive/30 p-3 text-sm"
                          key={`${issue.code}-${issue.row_number}-${issue.column_index}-${index}`}
                        >
                          <p className="font-medium">{issue.message}</p>
                          {(issue.row_number !== null ||
                            issue.column_index !== null) && (
                            <p className="mt-1 text-xs text-muted-foreground">
                              {issue.row_number !== null &&
                                `Riga ${issue.row_number}`}
                              {issue.row_number !== null &&
                                issue.column_index !== null &&
                                ' · '}
                              {issue.column_index !== null &&
                                `Colonna ${issue.column_index + 1}`}
                              {issue.header ? ` · ${issue.header}` : ''}
                            </p>
                          )}
                        </li>
                      ))}
                    </ul>
                  </CardContent>
                )}
              </Card>
            )}

            <div className="flex flex-wrap gap-3">
              <Button disabled={isBusy} onClick={submitValidation} type="button">
                {validate.isPending ? 'Validazione…' : 'Valida mapping'}
              </Button>
              {validation?.valid && (
                <Button
                  disabled={isBusy}
                  onClick={() => approve.mutate()}
                  type="button"
                >
                  <ShieldCheck aria-hidden="true" />
                  {approve.isPending
                    ? 'Importazione…'
                    : 'Approva e importa'}
                </Button>
              )}
            </div>
            {approve.error && (
              <p className="text-sm text-destructive" role="alert">
                {errorMessage(approve.error)}
              </p>
            )}
          </>
        )}

        {currentPreview.filename === null && (
          <Card>
            <CardHeader>
              <CardTitle>Carica il CSV delle risposte</CardTitle>
              <CardDescription>
                Le candidature verranno controllate rispetto agli slot specifici
                di ogni brano. Nessun dato sarà importato finché non approvi il
                risultato validato.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex items-center gap-3 text-sm text-muted-foreground">
              <FileUp aria-hidden="true" className="size-5" />
              Inizia selezionando un file CSV nella sezione qui sopra.
            </CardContent>
          </Card>
        )}
        <AlertDialog
          onOpenChange={(open) => {
            if (!open && !reset.isPending) setResetOpen(false)
          }}
          open={resetOpen}
        >
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Ripristinare l’importazione CSV?</AlertDialogTitle>
              <AlertDialogDescription>
                Verranno eliminati il CSV, le correzioni, il mapping e tutti i
                musicisti creati da questa importazione, con le relative
                candidature, commenti e dati collegati. I brani e i dati
                inseriti manualmente resteranno invariati. Dopo il ripristino
                potrai caricare un CSV sostitutivo.
              </AlertDialogDescription>
            </AlertDialogHeader>
            {reset.error && (
              <p className="text-sm text-destructive" role="alert">
                {errorMessage(reset.error)}
              </p>
            )}
            <AlertDialogFooter>
              <AlertDialogCancel disabled={reset.isPending}>
                Annulla
              </AlertDialogCancel>
              <AlertDialogAction
                disabled={reset.isPending}
                onClick={(event) => {
                  event.preventDefault()
                  reset.mutate()
                }}
                variant="destructive"
              >
                {reset.isPending ? 'Ripristino…' : 'Ripristina e continua'}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </section>
    </main>
  )
}

function CsvMessage({
  message,
  retry,
}: {
  message: string
  retry?: () => void
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Importazione CSV non disponibile</CardTitle>
        <CardDescription>{message}</CardDescription>
      </CardHeader>
      <CardContent className="flex gap-3">
        {retry && (
          <Button onClick={retry} variant="outline">
            Riprova
          </Button>
        )}
        <Button asChild variant="outline">
          <Link to="/admin">
            <ArrowLeft aria-hidden="true" />
            Torna alle Confetture
          </Link>
        </Button>
      </CardContent>
    </Card>
  )
}
