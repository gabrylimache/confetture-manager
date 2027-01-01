<?php

declare(strict_types=1);

namespace App\Routes;

use App\Algorithm\Engine;
use App\Domain\Notifications;
use App\Domain\Pdf;
use App\Domain\Publishing;
use App\Domain\SongProposals;
use App\Http\HttpError;
use App\Http\Json;
use App\Http\Params;
use App\Http\Schema;
use App\Http\Session;
use App\Http\SessionMiddleware;
use App\Support\Clock;
use App\Support\Db;
use App\Support\Dt;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/**
 * Area utenti senza password (routers/public.py, docs/06-area-utenti.md).
 * Le rotte sulle Confetture richiedono l'utente scelto dalla modale
 * (chiave di sessione `site_user_id`).
 */
final class PublicRoutes
{
    public const SESSION_KEY = 'site_user_id';
    public const SESSION_CREATED_KEY = 'site_user_created';
    /** 01 §3 K4: «Ci tengo» su al massimo 4 brani. */
    public const MAX_FAVORITES = 4;
    private const VISIBLE = "s.is_hidden = false AND (s.proposal_status IS NULL OR s.proposal_status <> 'rejected')";

    public function __construct(private readonly Db $db)
    {
    }

    private static function fold(string $value): string
    {
        return mb_convert_case($value, MB_CASE_FOLD, 'UTF-8');
    }

    private static function session(Request $request): Session
    {
        return $request->getAttribute(SessionMiddleware::ATTRIBUTE);
    }

    /** @return array<string, mixed>|null */
    private function sessionUser(Request $request): ?array
    {
        $userId = self::session($request)->get(self::SESSION_KEY);
        $user = is_int($userId) ? $this->db->one('SELECT * FROM site_users WHERE id = ?', [$userId]) : null;
        // Gli id si possono ripetere (utente cancellato, database svuotato): la
        // data di creazione evita che un vecchio cookie apra l'account di un altro.
        if ($user !== null && self::session($request)->get(self::SESSION_CREATED_KEY) !== $user['created_at']) {
            $user = null;
        }
        if ($user === null) {
            self::clearSessionUser($request);
        }

        return $user;
    }

    private static function clearSessionUser(Request $request): void
    {
        self::session($request)->remove(self::SESSION_KEY);
        self::session($request)->remove(self::SESSION_CREATED_KEY);
    }

    /** @return array<string, array<string, mixed>> */
    public static function usernameFields(): array
    {
        return [
            'username' => ['type' => 'str', 'min_length' => 1, 'max_length' => 100, 'validate' => self::stripped('Lo username è obbligatorio.')],
        ];
    }

    /** @return array<string, mixed> */
    private function siteUser(Request $request): array
    {
        return $this->sessionUser($request) ?? throw new HttpError(401, 'Scegli il tuo utente per continuare.');
    }

    /** @param array<string, mixed> $user @return array{id: int, username: string} */
    private static function userRead(array $user): array
    {
        return ['id' => (int) $user['id'], 'username' => $user['username']];
    }

    public static function register(App $app, Db $db): void
    {
        $routes = new self($db);

        $app->get('/api/public/users', static function (Request $request, Response $response) use ($db): Response {
            $users = $db->all('SELECT * FROM site_users');
            // Ordine alfabetico italiano, a parità di testo per id.
            usort($users, static fn (array $a, array $b): int => [self::fold($a['username']), (int) $a['id']] <=> [self::fold($b['username']), (int) $b['id']]);

            return Json::respond($response, array_map(self::userRead(...), $users));
        });

        $app->post('/api/public/users', static function (Request $request, Response $response) use ($db): Response {
            [$data] = Schema::validate(Json::body($request), self::usernameFields());
            // 06 D7: unico controllo è lo username identico già presente.
            if ($db->value('SELECT id FROM site_users WHERE username = ?', [$data['username']]) !== null) {
                throw new HttpError(409, 'Esiste già un utente con questo nome.');
            }
            try {
                $id = $db->insert('site_users', ['username' => $data['username'], 'created_at' => Clock::nowUtc()]);
            } catch (\PDOException $error) {
                if (($error->errorInfo[1] ?? null) === 1062) {
                    throw new HttpError(409, 'Esiste già un utente con questo nome.');
                }
                throw $error;
            }

            return Json::respond($response, ['id' => $id, 'username' => $data['username']], 201);
        });

        $app->get('/api/public/session', static function (Request $request, Response $response) use ($routes): Response {
            $user = $routes->sessionUser($request);

            return Json::respond($response, ['user' => $user === null ? null : self::userRead($user)]);
        });

        $app->post('/api/public/session', static function (Request $request, Response $response) use ($db): Response {
            [$data] = Schema::validate(Json::body($request), ['user_id' => ['type' => 'int', 'gt' => 0]]);
            $user = $db->one('SELECT * FROM site_users WHERE id = ?', [$data['user_id']]);
            if ($user === null) {
                throw new HttpError(404, 'Utente non trovato.');
            }
            self::session($request)->set(self::SESSION_KEY, (int) $user['id']);
            self::session($request)->set(self::SESSION_CREATED_KEY, $user['created_at']);

            return Json::respond($response, ['user' => self::userRead($user)]);
        });

        $app->delete('/api/public/session', static function (Request $request, Response $response): Response {
            // Toglie solo l'utente pubblico: un'eventuale sessione admin resta.
            self::clearSessionUser($request);

            return $response->withStatus(204);
        });

        $app->get('/api/public/confetture', static function (Request $request, Response $response) use ($routes, $db): Response {
            $routes->siteUser($request);
            $withSnapshot = array_flip(array_map('intval', $db->column('SELECT DISTINCT confettura_id FROM published_snapshots')));
            $rows = $db->all('SELECT * FROM confetture ORDER BY event_date DESC, id DESC');

            return Json::respond($response, array_map(static fn (array $c): array => [
                'id' => (int) $c['id'],
                'name' => $c['name'],
                'event_date' => $c['event_date'],
                'status' => $c['is_public_current'] ? 'current' : 'archived',
                'has_setlist' => isset($withSnapshot[(int) $c['id']]),
                'playlist_url' => $c['playlist_url'],
            ], $rows));
        });

        $app->get('/api/public/confetture/{confettura_id}/setlist', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $routes->siteUser($request);
            $id = Params::pathInt($args, 'confettura_id');
            if ($db->value('SELECT id FROM confetture WHERE id = ?', [$id]) === null) {
                throw new HttpError(404, 'Confettura non trovata.');
            }
            $snapshot = (new Publishing($db))->latest($id);
            if ($snapshot === null) {
                throw new HttpError(404, 'La scaletta di questa Confettura non è ancora disponibile.');
            }

            return Json::respond($response, self::setlistRead($id, $snapshot));
        });

        $app->get('/api/public/confetture/{confettura_id}/pdf', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $user = $routes->siteUser($request);
            $id = Params::pathInt($args, 'confettura_id');
            $musicianId = Params::query($request, 'musician_id', ['type' => 'int', 'gt' => 0, 'nullable' => true]);
            $mine = Params::query($request, 'mine', ['type' => 'bool', 'default' => false]);
            if ($mine) {
                // «Solo i miei brani»: il musicista dell'utente in questa Confettura.
                $musician = $routes->userMusician($id, $user);
                if ($musician === null) {
                    throw new HttpError(404, 'Non hai ancora brani in questa Confettura.');
                }
                $musicianId = (int) $musician['id'];
            }
            [$content, $filename] = (new Pdf($db))->latest($id, $musicianId, PdfRoutes::style($request));

            return PdfRoutes::respond($response, $content, $filename);
        });

        // Scaletta attuale senza scegliere un utente: solo l'ultima pubblicata
        // della Confettura attuale, mai le archiviate né i voti.
        $app->get('/api/public/current-setlist', static function (Request $request, Response $response) use ($db): Response {
            $confettura = $db->one('SELECT id, name, playlist_url FROM confetture WHERE is_public_current = true');
            $snapshot = $confettura === null ? null : (new Publishing($db))->latest((int) $confettura['id']);

            return Json::respond($response, [
                'confettura_name' => $confettura['name'] ?? null,
                'playlist_url' => $confettura['playlist_url'] ?? null,
                'setlist' => $snapshot === null ? null : self::setlistRead((int) $confettura['id'], $snapshot),
            ]);
        });

        $app->get('/api/public/current-setlist/pdf', static function (Request $request, Response $response) use ($db): Response {
            $musicianId = Params::query($request, 'musician_id', ['type' => 'int', 'gt' => 0, 'nullable' => true]);
            $style = PdfRoutes::style($request);
            $id = $db->value('SELECT id FROM confetture WHERE is_public_current = true');
            if ($id === null) {
                throw new HttpError(404, "Non c'è una Confettura attuale.");
            }
            [$content, $filename] = (new Pdf($db))->latest((int) $id, $musicianId, $style);

            return PdfRoutes::respond($response, $content, $filename);
        });

        $app->get('/api/public/confetture/{confettura_id}/ballot', static function (Request $request, Response $response, array $args) use ($routes): Response {
            $user = $routes->siteUser($request);
            $confettura = $routes->currentConfettura(Params::pathInt($args, 'confettura_id'));

            return Json::respond($response, $routes->ballot($confettura, $user));
        });

        $app->post('/api/public/confetture/{confettura_id}/ballot', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $user = $routes->siteUser($request);
            $id = Params::pathInt($args, 'confettura_id');
            [$data, $set] = Schema::validate(Json::body($request), [
                'declared_families' => ['type' => 'list', 'max_length' => 50, 'items' => ['type' => 'str'], 'default' => []],
                'declared_other' => ['type' => 'str', 'max_length' => 500, 'default' => ''],
                'general_comment' => ['type' => 'str', 'max_length' => 5000, 'default' => ''],
                'slot_ids' => ['type' => 'list', 'max_length' => 2000, 'items' => ['type' => 'int'], 'default' => []],
                'notes' => ['type' => 'list', 'max_length' => 500, 'default' => [], 'items' => ['type' => 'object', 'fields' => [
                    'song_id' => ['type' => 'int', 'gt' => 0],
                    'text' => ['type' => 'str', 'max_length' => 2000],
                ]]],
                'favorite_song_ids' => ['type' => 'list', 'max_length' => self::MAX_FAVORITES, 'items' => ['type' => 'int'], 'default' => []],
                // Si aggiorna solo se il campo è presente: il pulsante + non lo invia.
                'max_songs' => ['type' => 'int', 'ge' => 1, 'le' => 100, 'nullable' => true, 'default' => null],
            ]);
            $confettura = $routes->currentConfettura($id);
            if (!$confettura['voting_open']) {
                throw new HttpError(409, 'Le votazioni di questa Confettura sono chiuse.');
            }

            return $db->transaction(static function () use ($routes, $db, $confettura, $user, $data, $set, $response): Response {
                $routes->submitBallot($confettura, $user, $data, in_array('max_songs', $set, true));

                return Json::respond($response, $routes->ballot($confettura, $user));
            });
        });

        $app->get('/api/public/confetture/{confettura_id}/overview', static function (Request $request, Response $response, array $args) use ($routes): Response {
            $user = $routes->siteUser($request);
            $confettura = $routes->currentConfettura(Params::pathInt($args, 'confettura_id'));

            return Json::respond($response, $routes->overview($confettura, $user));
        });

        $app->post('/api/public/confetture/{confettura_id}/song-proposals', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $user = $routes->siteUser($request);
            $id = Params::pathInt($args, 'confettura_id');
            [$data] = Schema::validate(Json::body($request), self::proposalFields());
            $confettura = $routes->openConfettura($id);

            return $db->transaction(static function () use ($routes, $db, $confettura, $user, $data, $response): Response {
                $musician = $routes->getOrCreateMusician($confettura, $user);
                $songId = (new SongProposals($db))->create((int) $confettura['id'], $musician, self::proposalData($data));
                (new Notifications($db))->recordProposal($musician, $songId);

                return Json::respond($response, ['id' => $songId], 201);
            });
        });

        $app->put('/api/public/song-proposals/{song_id}', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $user = $routes->siteUser($request);
            $songId = Params::pathInt($args, 'song_id');
            [$data] = Schema::validate(Json::body($request), self::proposalFields());
            $confettura = $routes->proposalConfettura($songId);

            return $db->transaction(static function () use ($routes, $db, $confettura, $user, $songId, $data, $response): Response {
                (new SongProposals($db))->update($songId, $routes->userMusician((int) $confettura['id'], $user), self::proposalData($data));

                return Json::respond($response, ['id' => $songId]);
            });
        });

        $app->delete('/api/public/song-proposals/{song_id}', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $user = $routes->siteUser($request);
            $songId = Params::pathInt($args, 'song_id');
            $confettura = $routes->proposalConfettura($songId);
            (new SongProposals($db))->delete($songId, $routes->userMusician((int) $confettura['id'], $user));

            return $response->withStatus(204);
        });
    }

    /**
     * @param array<string, mixed> $snapshot riga di published_snapshots
     * @return array<string, mixed>
     */
    private static function setlistRead(int $id, array $snapshot): array
    {
        $content = Publishing::decodeContent($snapshot['snapshot_json']);
        $musicians = [];
        foreach ($content['songs'] as $song) {
            foreach ($song['slots'] as $slot) {
                if ($slot['assignee_id'] !== null && $slot['assignee'] !== null) {
                    $musicians[(int) $slot['assignee_id']] = $slot['assignee'];
                }
            }
        }
        $ids = array_keys($musicians);
        usort($ids, static fn (int $a, int $b): int => [self::fold($musicians[$a]), $a] <=> [self::fold($musicians[$b]), $b]);

        return [
            'confettura_id' => $id,
            'confettura_name' => $content['confettura_name'],
            'event_date' => $content['event_date'],
            'snapshot_kind' => $snapshot['kind'],
            'published_at' => Dt::iso($snapshot['published_at'], true),
            'songs' => array_map(static fn (array $song): array => [
                'position' => $song['position'],
                'title' => $song['title'],
                'tonality' => $song['tonality'],
                'public_notes' => $song['public_notes'],
                'slots' => array_map(static fn (array $slot): array => [
                    'display_name' => $slot['name'],
                    'musician' => $slot['assignee'],
                    'status' => $slot['state'],
                ], $song['slots']),
            ], $content['songs']),
            'musicians' => array_map(static fn (int $mid): array => ['id' => $mid, 'name' => $musicians[$mid]], $ids),
        ];
    }

    /** @return array<string, array<string, mixed>> */
    private static function proposalFields(): array
    {
        return [
            'title' => ['type' => 'str', 'min_length' => 1, 'max_length' => 200, 'validate' => self::stripped('Il titolo è obbligatorio.')],
            'link' => ['type' => 'str', 'max_length' => 500, 'nullable' => true, 'default' => null, 'validate' => static function (?string $value): ?string {
                $value = trim($value ?? '');
                if ($value === '') {
                    return null;
                }
                if (!str_starts_with($value, 'http://') && !str_starts_with($value, 'https://')) {
                    throw new \InvalidArgumentException('Il link deve iniziare con http:// o https://.');
                }

                return $value;
            }],
            'note' => ['type' => 'str', 'max_length' => 2000, 'default' => ''],
            'slots' => ['type' => 'list', 'max_length' => 30, 'default' => [], 'items' => ['type' => 'object', 'fields' => [
                'id' => ['type' => 'int', 'gt' => 0, 'nullable' => true, 'default' => null],
                'display_name' => ['type' => 'str', 'min_length' => 1, 'max_length' => 100, 'validate' => self::stripped('Il nome dello strumento è obbligatorio.')],
                'family' => ['type' => 'str', 'max_length' => 100, 'nullable' => true, 'default' => null],
                'i_play' => ['type' => 'bool', 'default' => false],
            ]]],
        ];
    }

    /** @param array<string, mixed> $data @return array<string, mixed> */
    private static function proposalData(array $data): array
    {
        return ['title' => $data['title'], 'link' => $data['link'], 'note' => trim($data['note']), 'slots' => $data['slots']];
    }

    private static function stripped(string $message): \Closure
    {
        return static function (string $value) use ($message): string {
            $value = trim($value);
            if ($value === '') {
                throw new \InvalidArgumentException($message);
            }

            return $value;
        };
    }

    /** @return array<string, mixed> */
    private function currentConfettura(int $id): array
    {
        $confettura = $this->db->one('SELECT * FROM confetture WHERE id = ?', [$id]);
        if ($confettura === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
        if (!$confettura['is_public_current']) {
            // 06 §3: le archiviate sono in sola lettura per gli utenti.
            throw new HttpError(409, 'Si può votare solo nella Confettura attuale.');
        }

        return $confettura;
    }

    /** @return array<string, mixed> */
    private function openConfettura(int $id): array
    {
        $confettura = $this->currentConfettura($id);
        if (!$confettura['voting_open']) {
            throw new HttpError(409, 'Le votazioni di questa Confettura sono chiuse.');
        }

        return $confettura;
    }

    /** @return array<string, mixed> */
    private function proposalConfettura(int $songId): array
    {
        $song = $this->db->one('SELECT confettura_id, proposal_status FROM songs WHERE id = ?', [$songId]);
        if ($song === null || $song['proposal_status'] === null) {
            throw new HttpError(404, 'Proposta non trovata.');
        }

        return $this->openConfettura((int) $song['confettura_id']);
    }

    /** @param array<string, mixed> $user @return array<string, mixed>|null */
    private function userMusician(int $confetturaId, array $user): ?array
    {
        return $this->db->one('SELECT * FROM musicians WHERE confettura_id = ? AND site_user_id = ?', [$confetturaId, $user['id']]);
    }

    /**
     * Il musicista che getOrCreateMusician userebbe, senza creare nulla: il
     * collegato all'utente oppure l'omonimo libero (null se va creato).
     *
     * @param array<string, mixed> $confettura @param array<string, mixed> $user @return array<string, mixed>|null
     */
    private function findMusician(array $confettura, array $user): ?array
    {
        $musician = $this->userMusician((int) $confettura['id'], $user);
        if ($musician !== null) {
            return $musician;
        }
        // Un musicista con lo stesso nome non ancora collegato viene collegato
        // all'utente; se è di un altro utente, errore.
        $musician = $this->db->one('SELECT * FROM musicians WHERE confettura_id = ? AND full_name = ?', [$confettura['id'], $user['username']]);
        if ($musician !== null && $musician['site_user_id'] !== null) {
            throw new HttpError(409, 'Esiste già un musicista con questo nome in questa Confettura.');
        }

        return $musician;
    }

    /** @param array<string, mixed> $confettura @param array<string, mixed> $user @return array<string, mixed> */
    private function getOrCreateMusician(array $confettura, array $user): array
    {
        $musician = $this->findMusician($confettura, $user);
        if ($musician !== null && $musician['site_user_id'] !== null) {
            return $musician;
        }
        if ($musician === null) {
            $id = $this->db->insert('musicians', [
                'confettura_id' => $confettura['id'], 'full_name' => $user['username'], 'declared_instruments_raw' => '',
                'admin_notes' => '', 'general_comment' => '', 'is_organizer' => false, 'site_user_id' => $user['id'],
                'created_at' => Clock::nowUtc(), 'updated_at' => Clock::nowUtc(),
            ]);
        } else {
            $id = (int) $musician['id'];
            $this->db->update('musicians', $id, ['site_user_id' => $user['id']]);
        }

        return $this->db->one('SELECT * FROM musicians WHERE id = ?', [$id]);
    }

    /** @return list<string> */
    private static function splitDeclared(string $raw): array
    {
        return array_values(array_filter(array_map('trim', explode(',', $raw)), static fn (string $part): bool => $part !== ''));
    }

    /** @param list<array<string, mixed>> $songs @return array<int, string> */
    private function proposers(array $songs, int $confetturaId): array
    {
        $names = [];
        foreach ($this->db->all('SELECT id, full_name FROM musicians WHERE confettura_id = ?', [$confetturaId]) as $row) {
            $names[(int) $row['id']] = $row['full_name'];
        }

        return $names;
    }

    /** @param array<string, mixed> $confettura @param array<string, mixed> $user @return array<string, mixed> */
    private function ballot(array $confettura, array $user): array
    {
        $confetturaId = (int) $confettura['id'];
        $songs = $this->db->all('SELECT s.* FROM songs s WHERE s.confettura_id = ? AND ' . self::VISIBLE . ' ORDER BY s.position, s.id', [$confetturaId]);
        $songIds = array_map(static fn (array $s): int => (int) $s['id'], $songs);
        $slots = $songIds === [] ? [] : $this->db->all('SELECT * FROM instrument_slots WHERE song_id IN ' . Db::in($songIds) . ' ORDER BY song_id, position, id', $songIds);
        $musician = $this->userMusician($confetturaId, $user);
        $selected = [];
        $notes = [];
        $favorites = [];
        if ($musician !== null) {
            $favorites = array_flip(array_map('intval', $this->db->column('SELECT song_id FROM musician_favorite_songs WHERE musician_id = ?', [$musician['id']])));
            $selected = array_flip(array_map('intval', $this->db->column('SELECT instrument_slot_id FROM applications WHERE musician_id = ?', [$musician['id']])));
            foreach ($this->db->all('SELECT song_id, text FROM application_comments WHERE musician_id = ?', [$musician['id']]) as $row) {
                $notes[(int) $row['song_id']] = $row['text'];
            }
        }
        $families = array_values(array_unique(array_column($slots, 'family')));
        $families = Engine::sortStable($families, static fn (string $a, string $b): int => strcmp(self::fold($a), self::fold($b)));
        $names = $this->proposers($songs, $confetturaId);
        $declared = $musician !== null ? self::splitDeclared($musician['declared_instruments_raw']) : [];
        $slotsBySong = array_fill_keys($songIds, []);
        foreach ($slots as $slot) {
            $slotsBySong[(int) $slot['song_id']][] = $slot;
        }
        $votedAt = $musician['voted_at'] ?? null;

        return [
            'confettura_id' => $confetturaId,
            'confettura_name' => $confettura['name'],
            'event_date' => $confettura['event_date'],
            'voting_open' => (bool) $confettura['voting_open'],
            'has_voted' => $votedAt !== null,
            'voted_at' => Dt::iso($votedAt, true),
            'families' => $families,
            'declared_families' => array_values(array_filter($declared, static fn (string $p): bool => in_array($p, $families, true))),
            'declared_other' => implode(', ', array_filter($declared, static fn (string $p): bool => !in_array($p, $families, true))),
            'general_comment' => $musician['general_comment'] ?? '',
            'max_songs' => isset($musician['max_songs']) ? (int) $musician['max_songs'] : null,
            'max_favorites' => self::MAX_FAVORITES,
            'songs' => array_map(static fn (array $song): array => [
                'id' => (int) $song['id'],
                'position' => (int) $song['position'],
                'title' => $song['title'],
                'tonality' => $song['tonality'],
                'note' => $notes[(int) $song['id']] ?? null,
                'favorite' => isset($favorites[(int) $song['id']]),
                'public_notes' => $song['public_notes'],
                'link' => $song['link'],
                'is_proposal' => $song['proposal_status'] === 'pending',
                'proposed_by' => $names[(int) ($song['proposed_by_musician_id'] ?? 0)] ?? null,
                'is_mine' => $musician !== null && $song['proposed_by_musician_id'] !== null && (int) $song['proposed_by_musician_id'] === (int) $musician['id'],
                'slots' => array_map(static fn (array $slot): array => [
                    'id' => (int) $slot['id'],
                    'display_name' => $slot['display_name'],
                    'family' => $slot['family'],
                    'selected' => isset($selected[(int) $slot['id']]),
                ], $slotsBySong[(int) $song['id']]),
            ], $songs),
        ];
    }

    /** @param array<string, mixed> $confettura @param array<string, mixed> $user @param array<string, mixed> $data */
    private function submitBallot(array $confettura, array $user, array $data, bool $maxSongsSet): void
    {
        $confetturaId = (int) $confettura['id'];
        $visibleSlots = [];
        foreach ($this->db->all('SELECT sl.id, sl.song_id FROM instrument_slots sl JOIN songs s ON s.id = sl.song_id WHERE s.confettura_id = ? AND ' . self::VISIBLE, [$confetturaId]) as $row) {
            $visibleSlots[(int) $row['id']] = (int) $row['song_id'];
        }
        $visibleSongs = array_flip([...array_values($visibleSlots), ...array_map('intval', $this->db->column('SELECT s.id FROM songs s WHERE s.confettura_id = ? AND ' . self::VISIBLE, [$confetturaId]))]);
        $families = array_flip($this->db->column('SELECT sl.family FROM instrument_slots sl JOIN songs s ON s.id = sl.song_id WHERE s.confettura_id = ? AND ' . self::VISIBLE, [$confetturaId]));
        foreach ($data['slot_ids'] as $slotId) {
            if (!isset($visibleSlots[$slotId])) {
                throw new HttpError(422, 'Uno degli strumenti scelti non appartiene a questa Confettura.');
            }
        }
        foreach ($data['notes'] as $note) {
            if (!isset($visibleSongs[$note['song_id']])) {
                throw new HttpError(422, 'Una nota si riferisce a un brano che non è in questa Confettura.');
            }
        }
        foreach ($data['favorite_song_ids'] as $songId) {
            if (!isset($visibleSongs[$songId])) {
                throw new HttpError(422, '«Ci tengo» si riferisce a un brano che non è in questa Confettura.');
            }
        }
        foreach ($data['declared_families'] as $family) {
            if (!isset($families[$family])) {
                throw new HttpError(422, 'Uno degli strumenti dichiarati non è previsto in questa Confettura.');
            }
        }

        // I controlli su «Ci tengo» precedono ogni scrittura: un voto respinto
        // non crea il musicista (con MySQL l'ID consumato non tornerebbe più).
        $found = $this->findMusician($confettura, $user);
        $existingSlots = $found === null ? [] : array_map('intval', $this->db->column('SELECT instrument_slot_id FROM applications WHERE musician_id = ?', [$found['id']]));
        $appliedSongs = [];
        foreach ([...$existingSlots, ...$data['slot_ids']] as $slotId) {
            if (isset($visibleSlots[$slotId])) {
                $appliedSongs[$visibleSlots[$slotId]] = true;
            }
        }
        foreach ($data['favorite_song_ids'] as $songId) {
            if (!isset($appliedSongs[$songId])) {
                throw new HttpError(422, 'Puoi segnare «Ci tengo» solo sui brani in cui hai scelto uno strumento.');
            }
        }
        $existingFavorites = $found === null ? [] : array_map('intval', $this->db->column('SELECT song_id FROM musician_favorite_songs WHERE musician_id = ?', [$found['id']]));
        $newFavorites = array_values(array_diff(array_unique($data['favorite_song_ids']), $existingFavorites));
        if (count($existingFavorites) + count($newFavorites) > self::MAX_FAVORITES) {
            throw new HttpError(422, 'Puoi segnare «Ci tengo» al massimo su ' . self::MAX_FAVORITES . ' brani.');
        }

        $musician = $this->getOrCreateMusician($confettura, $user);
        $musicianId = (int) $musician['id'];
        $changes = [
            'first_vote' => $musician['voted_at'] === null, 'slot_ids' => [], 'notes' => [], 'favorite_song_ids' => [],
            'declared' => [], 'general_comment' => '', 'max_songs_changed' => false, 'max_songs' => null,
        ];
        $updates = [];
        // 06 F1: il voto si può solo ampliare, mai ridurre.
        $declared = self::splitDeclared($musician['declared_instruments_raw']);
        foreach ([...$data['declared_families'], ...self::splitDeclared($data['declared_other'])] as $part) {
            if (!in_array($part, $declared, true)) {
                $declared[] = $part;
                $changes['declared'][] = $part;
            }
        }
        $updates['declared_instruments_raw'] = implode(', ', $declared);
        $comment = trim($data['general_comment']);
        if ($comment !== '' && $musician['general_comment'] === '') {
            $updates['general_comment'] = $comment;
            $changes['general_comment'] = $comment;
        }
        $newSlots = array_values(array_diff(array_unique($data['slot_ids']), $existingSlots));
        sort($newSlots);
        $changes['slot_ids'] = $newSlots;
        foreach ($newSlots as $slotId) {
            $this->db->insert('applications', ['musician_id' => $musicianId, 'instrument_slot_id' => $slotId, 'source' => 'form', 'created_at' => Clock::nowUtc()]);
        }
        $existingNotes = array_flip(array_map('intval', $this->db->column('SELECT song_id FROM application_comments WHERE musician_id = ?', [$musicianId])));
        foreach ($data['notes'] as $note) {
            $text = trim($note['text']);
            if ($text !== '' && !isset($existingNotes[$note['song_id']])) {
                $this->db->insert('application_comments', ['musician_id' => $musicianId, 'song_id' => $note['song_id'], 'text' => $text]);
                $existingNotes[$note['song_id']] = true;
                $changes['notes'][$note['song_id']] = $text;
            }
        }
        // «Ci tengo»: solo su brani dove si suona qualcosa, al massimo 4, e si
        // può solo aggiungere (06 F1). Controlli già fatti sopra.
        sort($newFavorites);
        foreach ($newFavorites as $songId) {
            $this->db->insert('musician_favorite_songs', ['musician_id' => $musicianId, 'song_id' => $songId]);
        }
        $changes['favorite_song_ids'] = $newFavorites;
        // Il massimo di brani è una preferenza: si può cambiare finché si vota.
        $currentMax = $musician['max_songs'] === null ? null : (int) $musician['max_songs'];
        if ($maxSongsSet && $data['max_songs'] !== $currentMax) {
            $updates['max_songs'] = $data['max_songs'];
            $changes['max_songs_changed'] = true;
            $changes['max_songs'] = $data['max_songs'];
        }
        if ($musician['voted_at'] === null) {
            $updates['voted_at'] = Clock::nowUtc();
        }
        $this->db->update('musicians', $musicianId, $updates);
        (new Notifications($this->db))->recordBallot($musician, $changes);
    }

    /** @param array<string, mixed> $confettura @param array<string, mixed> $user @return array<string, mixed> */
    private function overview(array $confettura, array $user): array
    {
        $confetturaId = (int) $confettura['id'];
        $me = $this->userMusician($confetturaId, $user);
        if ($me === null || $me['voted_at'] === null) {
            throw new HttpError(403, 'Vota prima per vedere come siamo messi.');
        }
        $songs = $this->db->all('SELECT s.* FROM songs s WHERE s.confettura_id = ? AND ' . self::VISIBLE . ' ORDER BY s.position, s.id', [$confetturaId]);
        $songIds = array_map(static fn (array $s): int => (int) $s['id'], $songs);
        $slots = $songIds === [] ? [] : $this->db->all('SELECT * FROM instrument_slots WHERE song_id IN ' . Db::in($songIds) . ' ORDER BY song_id, position, id', $songIds);
        $slotIds = array_map(static fn (array $s): int => (int) $s['id'], $slots);
        $musicians = [];
        foreach ($this->db->all('SELECT * FROM musicians WHERE confettura_id = ?', [$confetturaId]) as $row) {
            $musicians[(int) $row['id']] = $row;
        }
        $applied = array_fill_keys($slotIds, []);
        $confirmed = [];
        $locked = [];
        if ($slotIds !== []) {
            foreach ($this->db->all('SELECT instrument_slot_id, musician_id FROM applications WHERE instrument_slot_id IN ' . Db::in($slotIds), $slotIds) as $row) {
                $applied[(int) $row['instrument_slot_id']][(int) $row['musician_id']] = true;
            }
            foreach ($this->db->all('SELECT instrument_slot_id, musician_id, is_locked FROM assignments WHERE instrument_slot_id IN ' . Db::in($slotIds), $slotIds) as $row) {
                $confirmed[(int) $row['instrument_slot_id']] = (int) $row['musician_id'];
                if ($row['is_locked']) {
                    $locked[(int) $row['instrument_slot_id']] = true;
                }
            }
        }
        // Brano ufficialmente completo: obbligatori coperti e tutto bloccato.
        $songConfirmed = [];
        foreach ($songs as $song) {
            $songSlots = array_filter($slots, static fn (array $slot): bool => (int) $slot['song_id'] === (int) $song['id']);
            $assigned = array_filter($songSlots, static fn (array $slot): bool => isset($confirmed[(int) $slot['id']]));
            $ok = $song['proposal_status'] !== 'pending' && $assigned !== [];
            foreach ($songSlots as $slot) {
                if ($slot['is_required'] && !isset($confirmed[(int) $slot['id']])) {
                    $ok = false;
                }
            }
            foreach ($assigned as $slot) {
                if (!isset($locked[(int) $slot['id']])) {
                    $ok = false;
                }
            }
            $songConfirmed[(int) $song['id']] = $ok;
        }
        $singers = [];
        $players = [];
        $slotsBySong = array_fill_keys($songIds, []);
        foreach ($slots as $slot) {
            $slotId = (int) $slot['id'];
            $people = $applied[$slotId];
            if (isset($confirmed[$slotId])) {
                $people[$confirmed[$slotId]] = true;
            }
            $ids = array_keys($people);
            sort($ids);
            foreach ($ids as $mid) {
                if ($slot['is_vocal']) {
                    $singers[$mid] = true;
                } else {
                    $players[$mid] = true;
                }
            }
            $isFinal = $songConfirmed[(int) $slot['song_id']];
            $candidates = array_map(static fn (int $mid): array => [
                'name' => $musicians[$mid]['full_name'],
                'is_me' => $musicians[$mid]['site_user_id'] !== null && (int) $musicians[$mid]['site_user_id'] === (int) $user['id'],
                'status' => !$isFinal ? 'proposed' : (($confirmed[$slotId] ?? null) === $mid ? 'confirmed' : 'not_chosen'),
            ], $ids);
            // Prima il confermato, poi ordine alfabetico.
            $candidates = Engine::sortStable($candidates, static fn (array $a, array $b): int => [$a['status'] !== 'confirmed', self::fold($a['name'])] <=> [$b['status'] !== 'confirmed', self::fold($b['name'])]);
            $slotsBySong[(int) $slot['song_id']][] = [
                'id' => $slotId,
                'display_name' => $slot['display_name'],
                'is_vocal' => (bool) $slot['is_vocal'],
                'is_required' => (bool) $slot['is_required'],
                'candidates' => $candidates,
            ];
        }
        $voters = 0;
        foreach ($musicians as $mid => $musician) {
            $hasApplied = false;
            foreach ($applied as $people) {
                if (isset($people[$mid])) {
                    $hasApplied = true;
                    break;
                }
            }
            if ($musician['voted_at'] !== null || $hasApplied) {
                $voters++;
            }
        }
        $name = static fn (array $song): ?string => isset($musicians[(int) ($song['proposed_by_musician_id'] ?? 0)]) ? $musicians[(int) $song['proposed_by_musician_id']]['full_name'] : null;
        $isMine = static fn (array $song): bool => $song['proposed_by_musician_id'] !== null && (int) $song['proposed_by_musician_id'] === (int) $me['id'];
        $proposals = $this->db->all('SELECT * FROM songs WHERE confettura_id = ? AND proposal_status IS NOT NULL ORDER BY created_at DESC, id DESC', [$confetturaId]);

        return [
            'voters' => $voters,
            'singers' => count($singers),
            'players' => count($players),
            'songs' => array_map(static fn (array $song): array => [
                'id' => (int) $song['id'],
                'position' => (int) $song['position'],
                'title' => $song['title'],
                'tonality' => $song['tonality'],
                'public_notes' => $song['public_notes'],
                'link' => $song['link'],
                'is_proposal' => $song['proposal_status'] === 'pending',
                'proposed_by' => $name($song),
                'is_mine' => $isMine($song),
                'confirmed' => $songConfirmed[(int) $song['id']],
                'slots' => $slotsBySong[(int) $song['id']],
            ], $songs),
            'proposals' => array_map(static fn (array $song): array => [
                'id' => (int) $song['id'],
                'title' => $song['title'],
                'status' => $song['proposal_status'],
                'proposed_by' => $name($song),
                'is_mine' => $isMine($song),
                'link' => $song['link'],
                // Motivo del rifiuto scritto dall'admin: lo vedono tutti.
                'rejection_reason' => $song['proposal_status'] === 'rejected' && $song['admin_notes'] !== '' ? $song['admin_notes'] : null,
            ], $proposals),
        ];
    }
}
