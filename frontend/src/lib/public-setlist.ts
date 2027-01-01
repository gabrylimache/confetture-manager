import type { PublicSetlist } from '@/lib/site-user'

export type PublicSong = PublicSetlist['songs'][number]
export type PublicSlot = PublicSong['slots'][number]

// Nomi distinti dagli slot assegnati, ordinati in italiano.
export function musicianNames(setlist: { songs: PublicSong[] }): string[] {
  const names = new Set<string>()
  for (const song of setlist.songs) {
    for (const slot of song.slots) {
      if (slot.musician) names.add(slot.musician)
    }
  }
  return [...names].sort((left, right) => left.localeCompare(right, 'it'))
}

// Con un musicista selezionato: solo i brani in cui suona, e in ciascuno
// solo i suoi slot più quelli ancora da assegnare.
export function filterSongs(
  setlist: { songs: PublicSong[] },
  musician: string,
): PublicSong[] {
  if (!musician) return setlist.songs
  return setlist.songs
    .filter((song) => song.slots.some((slot) => slot.musician === musician))
    .map((song) => ({
      ...song,
      slots: song.slots.filter(
        (slot) => slot.musician === musician || slot.status === 'open',
      ),
    }))
}
