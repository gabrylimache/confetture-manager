// L'app installata riparte dalla pagina in cui era stata chiusa. Su iPhone
// l'icona riapre sempre l'indirizzo su cui è stata salvata, anche se quella
// Confettura non esiste più (segnalazione 2027-01-01). Qui si ricorda solo
// l'indirizzo dell'ultima pagina, nessun dato di dominio.
import { useEffect } from 'react'

const KEY = 'last-page'
const USER_PAGE = /^\/(scaletta|confetture\/\d+)?$/

export function lastPage(): string | null {
  try {
    const path = window.localStorage.getItem(KEY)
    return path && USER_PAGE.test(path) ? path : null
  } catch {
    return null
  }
}

/** Ricorda la pagina; con `null` non fa nulla (pagina non ancora valida). */
export function useRememberPage(path: string | null) {
  useEffect(() => {
    if (path === null) return
    try {
      window.localStorage.setItem(KEY, path)
    } catch {
      // Memoria del browser disattivata: si riparte dalla pagina iniziale.
    }
  }, [path])
}

/** Da chiamare una volta, prima di disegnare l'app. */
export function restoreLastPage() {
  const iosApp = (navigator as Navigator & { standalone?: boolean }).standalone === true
  if (!iosApp && !window.matchMedia('(display-mode: standalone)').matches) return
  const { pathname } = window.location
  // Su Android un indirizzo diverso da «/» può essere un link aperto apposta.
  if (pathname !== '/' && !(iosApp && USER_PAGE.test(pathname))) return
  const last = lastPage()
  if (last && last !== pathname) window.history.replaceState(null, '', last)
}
