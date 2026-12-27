import {
  DndContext,
  type DragEndEvent,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import {
  SortableContext,
  arrayMove,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { GripVertical, Plus, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { SLOT_PRESETS, type SlotDraft, numberedSlotNames } from '@/lib/slot-presets'

const MAX_PER_CLICK = 20

const selectClass =
  'h-8 rounded-lg border border-input bg-transparent px-2 text-xs outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30'

/**
 * Costruttore di slot: suggerimenti con quantità, nome libero e lista di
 * slot da creare, rinominabili e rimovibili prima della conferma.
 */
export function SlotBuilder({
  rows,
  onChange,
  existingNames = [],
  idPrefix,
}: {
  rows: SlotDraft[]
  onChange: (rows: SlotDraft[]) => void
  existingNames?: readonly string[]
  idPrefix: string
}) {
  const [counts, setCounts] = useState<Record<string, string>>({})
  const [freeName, setFreeName] = useState('')
  const nextKey = useRef(0)
  const makeKey = () => `${idPrefix}-${nextKey.current++}`

  function addPreset(preset: string) {
    const raw = Number.parseInt(counts[preset] ?? '1', 10)
    const count = Number.isFinite(raw) ? Math.min(Math.max(raw, 1), MAX_PER_CLICK) : 1
    const taken = [...existingNames, ...rows.map((row) => row.display_name)]
    const names = numberedSlotNames(preset, count, taken)
    onChange([
      ...rows,
      ...names.map((name) => ({
        key: makeKey(),
        display_name: name,
        family: preset,
        is_required: true,
      })),
    ])
    setCounts((current) => ({ ...current, [preset]: '1' }))
  }

  function addFreeName() {
    const name = freeName.trim()
    if (!name) return
    onChange([
      ...rows,
      { key: makeKey(), display_name: name, family: null, is_required: true },
    ])
    setFreeName('')
  }

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )

  function handleDragEnd({ active, over }: DragEndEvent) {
    if (!over || active.id === over.id) return
    const from = rows.findIndex((row) => row.key === active.id)
    const to = rows.findIndex((row) => row.key === over.id)
    if (from < 0 || to < 0) return
    onChange(arrayMove(rows, from, to))
  }

  function updateRow(key: string, updates: Partial<SlotDraft>) {
    onChange(rows.map((row) => (row.key === key ? { ...row, ...updates } : row)))
  }

  return (
    <div className="space-y-4">
      <div>
        <p className="text-sm font-medium">Strumenti suggeriti</p>
        <p className="text-xs text-muted-foreground">
          Scegli quanti ne vuoi e premi + (o Invio): con 3 chitarre ottieni Chitarra 1, 2 e 3,
          che puoi rinominare qui sotto.
        </p>
        <div className="mt-2 grid grid-cols-[repeat(auto-fill,minmax(14rem,1fr))] gap-2">
          {SLOT_PRESETS.map((preset) => (
            <div
              className="flex items-center gap-1.5 rounded-lg border bg-muted/30 py-1 pr-1 pl-2.5"
              key={preset}
            >
              <span className="min-w-0 flex-1 truncate text-sm" title={preset}>
                {preset}
              </span>
              <Input
                aria-label={`Quanti slot ${preset}`}
                className="h-7 w-12 px-1.5 text-center text-xs"
                inputMode="numeric"
                max={MAX_PER_CLICK}
                min={1}
                onChange={(event) =>
                  setCounts((current) => ({ ...current, [preset]: event.target.value }))
                }
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    event.preventDefault()
                    addPreset(preset)
                  }
                }}
                type="number"
                value={counts[preset] ?? '1'}
              />
              <Button
                aria-label={`Aggiungi ${preset}`}
                onClick={() => addPreset(preset)}
                size="icon-sm"
                type="button"
                variant="secondary"
              >
                <Plus aria-hidden="true" />
              </Button>
            </div>
          ))}
        </div>
      </div>

      <div className="flex gap-2">
        <Input
          aria-label="Altro strumento"
          maxLength={500}
          onChange={(event) => setFreeName(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              addFreeName()
            }
          }}
          placeholder="Altro strumento (es. Violino)"
          value={freeName}
        />
        <Button disabled={!freeName.trim()} onClick={addFreeName} type="button" variant="outline">
          <Plus aria-hidden="true" />
          Aggiungi
        </Button>
      </div>

      <div>
        <p className="text-sm font-medium">
          Slot da creare {rows.length > 0 && <span className="text-muted-foreground">({rows.length})</span>}
        </p>
        {rows.length > 1 && (
          <p className="text-xs text-muted-foreground">
            L’ordine qui sotto è quello degli strumenti nel brano: trascinali dalla maniglia ⋮⋮ per cambiarlo.
          </p>
        )}
        {rows.length === 0 ? (
          <p className="mt-2 rounded-lg border border-dashed p-3 text-sm text-muted-foreground">
            Nessuno slot ancora: usa i suggerimenti qui sopra.
          </p>
        ) : (
          <DndContext
            collisionDetection={closestCenter}
            onDragEnd={handleDragEnd}
            sensors={sensors}
          >
            <SortableContext
              items={rows.map((row) => row.key)}
              strategy={verticalListSortingStrategy}
            >
              <ul className="mt-2 space-y-2">
                {rows.map((row, index) => (
                  <SlotRow
                    index={index}
                    key={row.key}
                    onRemove={() => onChange(rows.filter((item) => item.key !== row.key))}
                    onUpdate={(updates) => updateRow(row.key, updates)}
                    row={row}
                  />
                ))}
              </ul>
            </SortableContext>
          </DndContext>
        )}
      </div>
    </div>
  )
}

function SlotRow({
  row,
  index,
  onUpdate,
  onRemove,
}: {
  row: SlotDraft
  index: number
  onUpdate: (updates: Partial<SlotDraft>) => void
  onRemove: () => void
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: row.key })
  const label = row.display_name || `slot ${index + 1}`

  return (
    <li
      className={cn(
        'flex flex-wrap items-center gap-2 rounded-lg border bg-card p-2 sm:flex-nowrap',
        isDragging && 'relative z-10 opacity-60 shadow-lg ring-1 ring-primary/50',
      )}
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
    >
      <Button
        aria-label={`Trascina ${label} per cambiare l’ordine`}
        className="cursor-grab touch-none text-muted-foreground active:cursor-grabbing"
        size="icon-sm"
        title="Trascina per cambiare l’ordine"
        type="button"
        variant="ghost"
        {...attributes}
        {...listeners}
      >
        <GripVertical aria-hidden="true" />
      </Button>
      <span className="w-4 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
        {index + 1}
      </span>
      <Input
        aria-label={`Nome slot ${index + 1}`}
        className="h-8 min-w-0 flex-1 basis-40"
        maxLength={500}
        onChange={(event) => onUpdate({ display_name: event.target.value })}
        required
        value={row.display_name}
      />
      <select
        aria-label={`Famiglia slot ${index + 1}`}
        className={selectClass}
        onChange={(event) => onUpdate({ family: event.target.value || null })}
        title="Famiglia: resta anche se rinomini lo slot"
        value={row.family ?? ''}
      >
        <option value="">Dal nome</option>
        {SLOT_PRESETS.map((preset) => (
          <option key={preset} value={preset}>
            {preset}
          </option>
        ))}
      </select>
      <Button
        aria-label={`${row.display_name || `Slot ${index + 1}`}: ${row.is_required ? 'obbligatorio' : 'facoltativo'}`}
        aria-pressed={row.is_required}
        className="w-28 shrink-0"
        onClick={() => onUpdate({ is_required: !row.is_required })}
        size="sm"
        title="Clicca per cambiare: uno slot facoltativo non serve a completare il brano"
        type="button"
        variant={row.is_required ? 'outline' : 'secondary'}
      >
        {row.is_required ? 'Obbligatorio' : 'Facoltativo'}
      </Button>
      <Button
        aria-label={`Rimuovi ${label}`}
        className="shrink-0 text-muted-foreground hover:text-destructive"
        onClick={onRemove}
        size="icon-sm"
        type="button"
        variant="ghost"
      >
        <X aria-hidden="true" />
      </Button>
    </li>
  )
}
