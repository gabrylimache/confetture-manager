// Area utenti senza password (docs/06-area-utenti.md, fetta 1).
import { apiFetch } from '@/lib/api'
import type { components, paths } from '@/lib/api-types'

export type SiteUser =
  paths['/api/public/users']['get']['responses'][200]['content']['application/json'][number]
export type SiteSession =
  paths['/api/public/session']['get']['responses'][200]['content']['application/json']
export type PublicConfettura =
  paths['/api/public/confetture']['get']['responses'][200]['content']['application/json'][number]
export type PublicSetlist =
  paths['/api/public/confetture/{confettura_id}/setlist']['get']['responses'][200]['content']['application/json']

export const siteSessionKey = ['public', 'session']
export const siteUsersKey = ['public', 'users']
export const publicConfettureKey = ['public', 'confetture']

export async function fetchSiteSession(): Promise<SiteSession> {
  const response = await apiFetch('/api/public/session')
  return (await response.json()) as SiteSession
}

export async function fetchSiteUsers(): Promise<SiteUser[]> {
  const response = await apiFetch('/api/public/users')
  return (await response.json()) as SiteUser[]
}

export async function createSiteUser(username: string): Promise<SiteUser> {
  const response = await apiFetch('/api/public/users', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username }),
  })
  return (await response.json()) as SiteUser
}

export async function selectSiteUser(userId: number): Promise<SiteSession> {
  const response = await apiFetch('/api/public/session', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_id: userId }),
  })
  return (await response.json()) as SiteSession
}

export async function leaveSiteUser(): Promise<void> {
  await apiFetch('/api/public/session', { method: 'DELETE' })
}

export async function fetchPublicConfetture(): Promise<PublicConfettura[]> {
  const response = await apiFetch('/api/public/confetture')
  return (await response.json()) as PublicConfettura[]
}

export async function fetchPublicSetlist(
  confetturaId: number,
): Promise<PublicSetlist> {
  const response = await apiFetch(
    `/api/public/confetture/${confetturaId}/setlist`,
  )
  return (await response.json()) as PublicSetlist
}

export type CurrentSetlist =
  paths['/api/public/current-setlist']['get']['responses'][200]['content']['application/json']

export const currentSetlistKey = ['public', 'current-setlist']

// Scaletta della Confettura attuale: non serve scegliere un utente.
export async function fetchCurrentSetlist(): Promise<CurrentSetlist> {
  const response = await apiFetch('/api/public/current-setlist')
  return (await response.json()) as CurrentSetlist
}

export function currentSetlistPdfUrl(musicianId?: number): string {
  const base = '/api/public/current-setlist/pdf'
  return musicianId === undefined ? base : `${base}?musician_id=${musicianId}`
}

export function publicPdfUrl(confetturaId: number, musicianId?: number): string {
  const base = `/api/public/confetture/${confetturaId}/pdf`
  return musicianId === undefined ? base : `${base}?musician_id=${musicianId}`
}

export type Ballot =
  paths['/api/public/confetture/{confettura_id}/ballot']['get']['responses'][200]['content']['application/json']
export type BallotSubmit =
  paths['/api/public/confetture/{confettura_id}/ballot']['post']['requestBody']['content']['application/json']

export const ballotKey = (confetturaId: number) => ['public', 'ballot', confetturaId]

export async function fetchBallot(confetturaId: number): Promise<Ballot> {
  const response = await apiFetch(`/api/public/confetture/${confetturaId}/ballot`)
  return (await response.json()) as Ballot
}

export async function submitBallot(
  confetturaId: number,
  payload: BallotSubmit,
): Promise<Ballot> {
  const response = await apiFetch(`/api/public/confetture/${confetturaId}/ballot`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return (await response.json()) as Ballot
}

export type Overview =
  paths['/api/public/confetture/{confettura_id}/overview']['get']['responses'][200]['content']['application/json']

export const overviewKey = (confetturaId: number) => ['public', 'overview', confetturaId]

export async function fetchOverview(confetturaId: number): Promise<Overview> {
  const response = await apiFetch(`/api/public/confetture/${confetturaId}/overview`)
  return (await response.json()) as Overview
}

// --- Canzoni proposte dagli utenti (docs/06-area-utenti.md §11.3) -----------

export type SongProposalWrite = components['schemas']['SongProposalWrite']

export async function createSongProposal(
  confetturaId: number,
  payload: SongProposalWrite,
): Promise<number> {
  const response = await apiFetch(`/api/public/confetture/${confetturaId}/song-proposals`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return ((await response.json()) as { id: number }).id
}

export async function updateSongProposal(
  songId: number,
  payload: SongProposalWrite,
): Promise<void> {
  await apiFetch(`/api/public/song-proposals/${songId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export async function deleteSongProposal(songId: number): Promise<void> {
  await apiFetch(`/api/public/song-proposals/${songId}`, { method: 'DELETE' })
}
