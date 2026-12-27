// Strumenti suggeriti quando si aggiungono slot a un brano. Il nome del
// suggerimento è anche la famiglia: rinominando lo slot la famiglia resta.
export const SLOT_PRESETS = [
  'Batteria',
  'Basso',
  'Tastiere',
  'Voce',
  'Chitarra',
  'Shaker/Tamburello',
  'Sax',
  'Cori',
] as const

export type SlotDraft = {
  key: string
  display_name: string
  /** null = famiglia dedotta dal nome lato server. */
  family: string | null
  is_required: boolean
}

const normalize = (value: string) => value.trim().toLocaleLowerCase('it')

/**
 * Nomi per `count` nuovi slot di `base`, evitando quelli già presenti.
 * 1 slot nuovo e nessun omonimo → "Chitarra"; altrimenti "Chitarra 1, 2, 3"
 * oppure si continua la numerazione esistente ("Chitarra" conta come 1).
 */
export function numberedSlotNames(
  base: string,
  count: number,
  taken: readonly string[],
): string[] {
  const target = normalize(base)
  let highest = 0
  for (const name of taken) {
    const value = normalize(name)
    if (value === target) {
      highest = Math.max(highest, 1)
      continue
    }
    const match = /^(.*)\s(\d+)$/.exec(value)
    if (match && match[1] === target) highest = Math.max(highest, Number(match[2]))
  }
  if (highest === 0 && count === 1) return [base]
  const start = highest + 1
  return Array.from({ length: count }, (_, index) => `${base} ${start + index}`)
}
