import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useOutletContext } from 'react-router-dom'
import { toast } from 'sonner'
import { ApiError } from '@/lib/api'
import {
  type BallotSubmit,
  type SiteUser,
  ballotKey,
  overviewKey,
  siteSessionKey,
  submitBallot,
} from '@/lib/site-user'

// Utente scelto dalla modale, fornito da UserLayout.
export function useSiteUser(): SiteUser {
  return useOutletContext<SiteUser>()
}

// Se la sessione utente non è più valida, torna alla modale.
export function useResetOnUnauthorized(error: unknown) {
  const queryClient = useQueryClient()
  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) {
      queryClient.setQueryData(siteSessionKey, { user: null })
    }
  }, [error, queryClient])
}

/** Invio additivo del voto dalla scaletta (06 §11.1): stesso endpoint del form. */
export function useBallotAction(confetturaId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: Partial<BallotSubmit>) =>
      submitBallot(confetturaId, {
        declared_other: '',
        general_comment: '',
        ...payload,
      }),
    onSuccess: (ballot) => {
      queryClient.setQueryData(ballotKey(confetturaId), ballot)
      void queryClient.invalidateQueries({ queryKey: overviewKey(confetturaId) })
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : 'Invio non riuscito.'),
  })
}
