import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, TriangleAlert } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { ConfetturaLinks } from '@/components/confettura-links'
import { SetlistView } from '@/components/setlist-view'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  ballotKey,
  fetchBallot,
  fetchPublicConfetture,
  fetchPublicSetlist,
  publicConfettureKey,
  publicPdfUrl,
} from '@/lib/site-user'
import { useResetOnUnauthorized, useSiteUser } from '@/lib/site-user-hooks'
import { BallotForm } from '@/pages/user/BallotForm'
import { VotesOverview } from '@/pages/user/VotesOverview'

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString('it-IT', {
    day: 'numeric',
    month: 'long',
    hour: '2-digit',
    minute: '2-digit',
  })
}

// Confettura attuale: form di voto finché l'utente non ha votato (06 §3).
function CurrentConfettura({
  confetturaId,
  name,
  playlistUrl,
  hasSetlist,
}: {
  confetturaId: number
  name: string
  playlistUrl: string | null
  hasSetlist: boolean
}) {
  const ballot = useQuery({
    queryKey: ballotKey(confetturaId),
    queryFn: () => fetchBallot(confetturaId),
  })
  useResetOnUnauthorized(ballot.error)

  if (ballot.isPending) {
    return <p className="text-muted-foreground">Caricamento…</p>
  }
  if (ballot.isError) {
    return (
      <p className="text-muted-foreground">
        Impossibile caricare il form. Riprova tra poco.
      </p>
    )
  }
  const data = ballot.data
  // 06 §11.1: il form alla cieca solo fino al primo invio, poi solo la scaletta.
  const showForm = data.voting_open && !data.has_voted

  return (
    <>
      <p className="text-sm font-medium text-muted-foreground">CONFETTURA ATTUALE</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">{name}</h1>
      <ConfetturaLinks
        confetturaId={confetturaId}
        hasSetlist={hasSetlist}
        playlistUrl={playlistUrl}
      />

      {showForm ? (
        <div className="mt-6 flex items-start gap-3 rounded-xl border border-amber-500/50 bg-amber-500/10 p-4 text-sm">
          <TriangleAlert className="mt-0.5 size-5 shrink-0 text-amber-500" />
          <p>
            <strong>Devi ancora votare.</strong> Scegli gli strumenti che vorresti
            suonare in ciascun brano e invia il voto. Vedrai le scelte degli altri
            solo dopo aver votato.
          </p>
        </div>
      ) : null}

      {data.has_voted && data.voted_at ? (
        <p className="mt-4 text-sm text-muted-foreground">
          Hai votato il {formatDateTime(data.voted_at)}.{' '}
          {data.voting_open
            ? 'Puoi aggiungere scelte qui sotto, ma non togliere quelle già inviate.'
            : 'Le votazioni sono chiuse.'}
        </p>
      ) : null}

      {!data.has_voted && !data.voting_open ? (
        <Card className="mt-6">
          <CardHeader>
            <CardTitle className="text-base">Le votazioni sono chiuse</CardTitle>
            <CardDescription>
              Non è più possibile inviare il voto per questa Confettura.
            </CardDescription>
          </CardHeader>
        </Card>
      ) : null}

      {showForm ? (
        <div className="mt-8">
          <BallotForm ballot={data} />
        </div>
      ) : null}

      {data.has_voted ? (
        <VotesOverview ballot={data} confetturaId={confetturaId} votingOpen={data.voting_open} />
      ) : null}
    </>
  )
}

export function UserConfetturaPage() {
  const user = useSiteUser()
  const confetturaId = Number(useParams().id)
  const confetture = useQuery({
    queryKey: publicConfettureKey,
    queryFn: fetchPublicConfetture,
  })
  const confettura = confetture.data?.find((item) => item.id === confetturaId)
  const isArchived = confettura?.status === 'archived'
  const setlist = useQuery({
    queryKey: ['public', 'setlist', confetturaId],
    queryFn: () => fetchPublicSetlist(confetturaId),
    enabled: isArchived && confettura.has_setlist,
  })
  useResetOnUnauthorized(confetture.error ?? setlist.error)

  return (
    <section className="mx-auto max-w-4xl px-5 py-10 sm:px-8 sm:py-14">
      <Button asChild className="mb-8" size="sm" variant="ghost">
        <Link to="/">
          <ArrowLeft />
          Tutte le Confetture
        </Link>
      </Button>

      {confetture.isPending ? (
        <p className="text-muted-foreground">Caricamento…</p>
      ) : !confettura ? (
        <p className="text-muted-foreground">Confettura non trovata.</p>
      ) : !isArchived ? (
        <CurrentConfettura
          confetturaId={confettura.id}
          hasSetlist={confettura.has_setlist}
          name={confettura.name}
          playlistUrl={confettura.playlist_url}
        />
      ) : !confettura.has_setlist ? (
        <p className="text-muted-foreground">
          La scaletta di questa Confettura non è disponibile.
        </p>
      ) : setlist.isPending ? (
        <p className="text-muted-foreground">Caricamento della scaletta…</p>
      ) : setlist.isError ? (
        <p className="text-muted-foreground">
          Impossibile caricare la scaletta. Riprova tra poco.
        </p>
      ) : (
        <SetlistView
          data={setlist.data}
          generalPdfUrl={publicPdfUrl(confetturaId)}
          initialMusician={user.username}
          personalPdfUrl={(name) => {
            const musician = setlist.data.musicians.find(
              (item) => item.name === name,
            )
            return musician ? publicPdfUrl(confetturaId, musician.id) : undefined
          }}
        />
      )}
    </section>
  )
}
