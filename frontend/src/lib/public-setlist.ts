// Formato di `latest.json` pubblicato su confetture-pubblico (schema_version 1).
// Non arriva dall'API FastAPI, quindi non è coperto da `npm run gen:api`.

export const PUBLIC_SITE_BASE = '/public-site'

export type PublicSlotStatus = 'locked' | 'tentative' | 'open'

export type PublicSlot = {
  display_name: string
  musician: string | null
  status: PublicSlotStatus
}

export type PublicSong = {
  position: number
  title: string
  tonality: string | null
  public_notes: string
  slots: PublicSlot[]
}

export type PublicManifest = {
  schema_version: number
  confettura_name: string
  event_date: string
  snapshot_kind: 'official' | 'provisional'
  published_at: string
  songs: PublicSong[]
  pdfs?: {
    general?: string
    by_musician?: Record<string, string>
  }
}

export async function fetchPublicManifest(): Promise<PublicManifest> {
  const response = await fetch(`${PUBLIC_SITE_BASE}/latest.json`, {
    cache: 'no-store',
  })
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`)
  }
  return (await response.json()) as PublicManifest
}

export function publicAssetUrl(path: string): string {
  return `${PUBLIC_SITE_BASE}/${path.replace(/^\.?\//, '')}`
}

// Stessa logica di app.js: nomi distinti dagli slot assegnati, ordinati in italiano.
export function musicianNames(manifest: { songs: PublicSong[] }): string[] {
  const names = new Set<string>()
  for (const song of manifest.songs) {
    for (const slot of song.slots) {
      if (slot.musician) names.add(slot.musician)
    }
  }
  return [...names].sort((left, right) => left.localeCompare(right, 'it'))
}

// Con un musicista selezionato: solo i brani in cui suona, e in ciascuno
// solo i suoi slot più quelli ancora da assegnare.
export function filterSongs(
  manifest: { songs: PublicSong[] },
  musician: string,
): PublicSong[] {
  if (!musician) return manifest.songs
  return manifest.songs
    .filter((song) => song.slots.some((slot) => slot.musician === musician))
    .map((song) => ({
      ...song,
      slots: song.slots.filter(
        (slot) => slot.musician === musician || slot.status === 'open',
      ),
    }))
}
