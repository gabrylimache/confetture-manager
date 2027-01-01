<?php

declare(strict_types=1);

namespace App\Domain;

use App\Config;
use App\Http\HttpError;
use App\Support\Db;

/**
 * Pubblica l'ultimo snapshot sul sito GitHub Pages con un solo commit
 * atomico tramite la Git Data API (services/publish_github/).
 */
final class PublishToSite
{
    public const BRANCH = 'main';
    public const COMMIT_MESSAGE = 'Pubblica aggiornamento Confetture';
    private const API = 'https://api.github.com';

    /** @var callable(string, string, array<string, string>, ?string): array{0: int, 1: string} */
    private $transport;

    /** @param callable(string, string, array<string, string>, ?string): array{0: int, 1: string}|null $transport */
    public function __construct(private readonly Db $db, private readonly Config $config, ?callable $transport = null)
    {
        $this->transport = $transport ?? self::curl(...);
    }

    /** @return array{published_at: string, uploaded_files: int, site_url: string} */
    public function publish(int $confetturaId): array
    {
        if ($this->db->value('SELECT id FROM confetture WHERE id = ?', [$confetturaId]) === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
        $snapshot = (new Publishing($this->db))->latest($confetturaId);
        if ($snapshot === null) {
            throw new HttpError(404, 'Crea uno snapshot prima di pubblicare sul sito.');
        }
        if (!in_array($snapshot['kind'], ['provisional', 'official'], true)) {
            throw new HttpError(409, 'Tipo di snapshot non valido nel database.');
        }
        [$repo, $token] = $this->settings();
        $content = Publishing::decodeContent($snapshot['snapshot_json']);
        $files = self::files($snapshot, $content);
        $this->upload($repo, $token, $files);
        [$owner, $name] = explode('/', $repo, 2);

        return [
            'published_at' => (new \DateTimeImmutable('now', new \DateTimeZone('UTC')))->format('Y-m-d\TH:i:s.u\Z'),
            'uploaded_files' => count($files),
            'site_url' => "https://$owner.github.io/$name/",
        ];
    }

    /** @return array{0: string, 1: string} */
    public function settings(): array
    {
        $repo = trim($this->config->ghPagesRepo);
        $token = trim($this->config->ghPagesToken);
        if ($repo === '' || $token === '') {
            throw new HttpError(502, 'Configura GH_PAGES_REPO e GH_PAGES_TOKEN nel file .env locale.');
        }
        if (preg_match('/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/', $repo) !== 1) {
            throw new HttpError(502, 'GH_PAGES_REPO deve avere il formato proprietario/repository.');
        }

        return [$repo, $token];
    }

    /**
     * PDF generale, PDF personali e data/latest.json (payloads.py).
     *
     * @param array<string, mixed> $snapshot
     * @param array<string, mixed> $content
     * @return list<array{path: string, content: string}>
     */
    public static function files(array $snapshot, array $content): array
    {
        $names = [];
        foreach ($content['songs'] as $song) {
            foreach ($song['slots'] as $slot) {
                if ($slot['assignee_id'] !== null && $slot['assignee'] !== null && !isset($names[$slot['assignee_id']])) {
                    $names[$slot['assignee_id']] = $slot['assignee'];
                }
            }
        }
        $used = [];
        $personal = [];
        foreach ($names as $musicianId => $name) {
            $path = 'pdfs/scaletta-' . self::uniqueSlug($name, $musicianId, $used) . '.pdf';
            [$pdf] = Pdf::build($snapshot, $content, $musicianId, $name);
            $personal[$musicianId] = ['path' => $path, 'content' => $pdf];
        }
        [$general] = Pdf::build($snapshot, $content, null);
        $manifest = self::manifest($snapshot, $content, array_map(static fn (array $f): string => $f['path'], $personal));

        return [
            ['path' => 'pdfs/scaletta-generale.pdf', 'content' => $general],
            ...array_values($personal),
            ['path' => 'data/latest.json', 'content' => self::pythonIndentedJson($manifest)],
        ];
    }

    /**
     * @param array<string, mixed> $snapshot
     * @param array<string, mixed> $content
     * @param array<int, string> $pdfByMusician
     * @return array<string, mixed>
     */
    public static function manifest(array $snapshot, array $content, array $pdfByMusician): array
    {
        $paths = [];
        $used = [];
        foreach ($content['songs'] as $song) {
            foreach ($song['slots'] as $slot) {
                $id = $slot['assignee_id'];
                $name = $slot['assignee'];
                if ($id === null || $name === null || !isset($pdfByMusician[$id]) || isset($paths[$name])) {
                    continue;
                }
                $paths[$name] = 'pdfs/scaletta-' . self::uniqueSlug($name, $id, $used) . '.pdf';
            }
        }
        $published = new \DateTimeImmutable($snapshot['published_at'], new \DateTimeZone('UTC'));
        $micro = $published->format('u');

        return [
            'schema_version' => 1,
            'confettura_name' => $content['confettura_name'],
            'event_date' => $content['event_date'],
            'snapshot_kind' => $snapshot['kind'],
            'published_at' => $published->format('Y-m-d\TH:i:s') . ($micro === '000000' ? '' : '.' . $micro) . 'Z',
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
            'pdfs' => ['general' => 'pdfs/scaletta-generale.pdf', 'by_musician' => (object) $paths],
        ];
    }

    public static function slug(string $value): string
    {
        $ascii = class_exists(\Normalizer::class)
            ? (string) preg_replace('/[^\x00-\x7F]/u', '', (string) \Normalizer::normalize($value, \Normalizer::FORM_KD))
            : (string) iconv('UTF-8', 'ASCII//TRANSLIT//IGNORE', $value);
        $slug = trim((string) preg_replace('/[^a-z0-9]+/', '_', strtolower($ascii)), '_');

        return $slug === '' ? 'musicista' : $slug;
    }

    /** @param array<string, true> $used */
    public static function uniqueSlug(string $value, int $musicianId, array &$used): string
    {
        $base = self::slug($value);
        $slug = $base;
        $suffix = 1;
        while (isset($used[$slug])) {
            $suffix++;
            $slug = $suffix > 2 ? "{$base}_{$musicianId}_{$suffix}" : "{$base}_{$musicianId}";
        }
        $used[$slug] = true;

        return $slug;
    }

    /** JSON come json.dumps(indent=2, ensure_ascii=False) di Python. */
    public static function pythonIndentedJson(mixed $data): string
    {
        $json = json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
        $json = (string) preg_replace_callback('/^( +)/m', static fn (array $m): string => str_repeat(' ', intdiv(strlen($m[1]), 4) * 2), $json);

        return str_replace(['{}', '[]'], ['{}', '[]'], $json);
    }

    /** @param list<array{path: string, content: string}> $files */
    public function upload(string $repo, string $token, array $files): void
    {
        if ($files === []) {
            return;
        }
        $head = $this->json('GET', "/repos/$repo/git/ref/heads/" . self::BRANCH, $token);
        $headSha = is_array($head['object'] ?? null) ? ($head['object']['sha'] ?? null) : null;
        if (!is_string($headSha)) {
            throw new HttpError(502, 'GitHub non ha restituito lo SHA del branch.');
        }
        $commit = $this->json('GET', "/repos/$repo/git/commits/$headSha", $token);
        $baseTree = is_array($commit['tree'] ?? null) ? ($commit['tree']['sha'] ?? null) : null;
        if (!is_string($baseTree)) {
            throw new HttpError(502, "GitHub non ha restituito l'albero del commit.");
        }
        $entries = [];
        foreach ($files as $file) {
            $blob = $this->json('POST', "/repos/$repo/git/blobs", $token, ['content' => base64_encode($file['content']), 'encoding' => 'base64']);
            if (!is_string($blob['sha'] ?? null)) {
                throw new HttpError(502, 'GitHub non ha restituito lo SHA del blob.');
            }
            $entries[] = ['path' => $file['path'], 'mode' => '100644', 'type' => 'blob', 'sha' => $blob['sha']];
        }
        $tree = $this->json('POST', "/repos/$repo/git/trees", $token, ['base_tree' => $baseTree, 'tree' => $entries]);
        if (!is_string($tree['sha'] ?? null)) {
            throw new HttpError(502, "GitHub non ha restituito lo SHA dell'albero.");
        }
        $newCommit = $this->json('POST', "/repos/$repo/git/commits", $token, ['message' => self::COMMIT_MESSAGE, 'tree' => $tree['sha'], 'parents' => [$headSha]]);
        if (!is_string($newCommit['sha'] ?? null)) {
            throw new HttpError(502, 'GitHub non ha restituito lo SHA del commit.');
        }
        [$status] = $this->send('PATCH', "/repos/$repo/git/refs/heads/" . self::BRANCH, $token, ['sha' => $newCommit['sha'], 'force' => false]);
        if ($status >= 400) {
            self::fail($status);
        }
    }

    /** @param array<string, mixed>|null $body @return array<string, mixed> */
    private function json(string $method, string $path, string $token, ?array $body = null): array
    {
        [$status, $raw] = $this->send($method, $path, $token, $body);
        if ($status >= 400) {
            self::fail($status);
        }
        $data = json_decode($raw, true);
        if ($data === null && trim($raw) !== 'null') {
            throw new HttpError(502, 'GitHub ha restituito una risposta non valida.');
        }
        if (!is_array($data) || array_is_list($data) && $data !== []) {
            throw new HttpError(502, 'GitHub ha restituito una risposta inattesa.');
        }

        return $data;
    }

    /** @param array<string, mixed>|null $body @return array{0: int, 1: string} */
    private function send(string $method, string $path, string $token, ?array $body): array
    {
        $headers = [
            'Authorization' => "Bearer $token",
            'Accept' => 'application/vnd.github+json',
            'X-GitHub-Api-Version' => '2022-11-28',
            'User-Agent' => 'confetture-manager',
        ];
        if ($body !== null) {
            $headers['Content-Type'] = 'application/json';
        }

        return ($this->transport)($method, self::API . $path, $headers, $body === null ? null : json_encode($body, JSON_THROW_ON_ERROR));
    }

    private static function fail(int $status): never
    {
        $message = match (true) {
            $status === 401, $status === 403 => 'GitHub ha rifiutato la richiesta: controlla token, permessi Contents e limiti API.',
            $status === 404 => 'Repository GitHub non trovato o non accessibile al token.',
            $status === 409 => 'Il repository è cambiato durante la pubblicazione. Riprova.',
            $status === 422 => 'GitHub ha rifiutato i dati inviati (richiesta non valida).',
            $status === 429 => 'GitHub ha raggiunto il limite di richieste. Riprova più tardi.',
            $status >= 500 => 'GitHub non è al momento raggiungibile. Riprova più tardi.',
            default => "GitHub ha rifiutato la pubblicazione (HTTP $status).",
        };
        throw new HttpError(502, $message);
    }

    /** @param array<string, string> $headers @return array{0: int, 1: string} */
    private static function curl(string $method, string $url, array $headers, ?string $body): array
    {
        $handle = curl_init($url);
        curl_setopt_array($handle, [
            CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 20,
            CURLOPT_HTTPHEADER => array_map(static fn (string $k, string $v): string => "$k: $v", array_keys($headers), $headers),
        ]);
        if ($body !== null) {
            curl_setopt($handle, CURLOPT_POSTFIELDS, $body);
        }
        $raw = curl_exec($handle);
        $errno = curl_errno($handle);
        $status = (int) curl_getinfo($handle, CURLINFO_RESPONSE_CODE);
        curl_close($handle);
        if ($errno === CURLE_OPERATION_TIMEDOUT) {
            throw new HttpError(502, 'Timeout durante la pubblicazione su GitHub. Riprova.');
        }
        if ($raw === false || $errno !== 0) {
            throw new HttpError(502, 'GitHub non è raggiungibile. Verifica la connessione e riprova.');
        }

        return [$status, (string) $raw];
    }
}
