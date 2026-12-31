<?php

declare(strict_types=1);

namespace App\Http;

use Psr\Http\Message\ResponseInterface;
use Psr\Http\Message\ServerRequestInterface;
use Psr\Http\Server\MiddlewareInterface;
use Psr\Http\Server\RequestHandlerInterface;

/**
 * Cookie di sessione `confetture_session`: JSON in base64url più firma
 * HMAC-SHA256 con SECRET_KEY. HttpOnly, SameSite=Lax, Secure in produzione,
 * senza scadenza (dura finché il browser resta aperto), come oggi.
 */
final class SessionMiddleware implements MiddlewareInterface
{
    public const COOKIE = 'confetture_session';
    public const ATTRIBUTE = 'session';

    public function __construct(private readonly string $secretKey, private readonly bool $secure)
    {
    }

    public function process(ServerRequestInterface $request, RequestHandlerInterface $handler): ResponseInterface
    {
        $cookie = $request->getCookieParams()[self::COOKIE] ?? null;
        $data = is_string($cookie) ? $this->decode($cookie) : null;
        $session = new Session($data ?? []);

        $response = $handler->handle($request->withAttribute(self::ATTRIBUTE, $session));

        if ($session->all() !== []) {
            if ($session->isModified() || $data === null) {
                $response = $response->withAddedHeader('Set-Cookie', $this->header($this->encode($session->all())));
            }
        } elseif ($data !== null) {
            $response = $response->withAddedHeader(
                'Set-Cookie',
                $this->header('null', 'expires=Thu, 01 Jan 1970 00:00:00 GMT; '),
            );
        }

        return $response;
    }

    /** @param array<string, mixed> $data */
    public function encode(array $data): string
    {
        $payload = rtrim(strtr(base64_encode(json_encode($data, JSON_THROW_ON_ERROR)), '+/', '-_'), '=');

        return $payload . '.' . $this->sign($payload);
    }

    /** @return array<string, mixed>|null */
    public function decode(string $cookie): ?array
    {
        $parts = explode('.', $cookie);
        if (count($parts) !== 2 || !hash_equals($this->sign($parts[0]), $parts[1])) {
            return null;
        }
        $json = base64_decode(strtr($parts[0], '-_', '+/'), true);
        $data = $json === false ? null : json_decode($json, true);

        return is_array($data) ? $data : null;
    }

    private function sign(string $payload): string
    {
        return rtrim(strtr(base64_encode(hash_hmac('sha256', $payload, $this->secretKey, true)), '+/', '-_'), '=');
    }

    private function header(string $value, string $extra = ''): string
    {
        return sprintf(
            '%s=%s; path=/; %shttponly; samesite=lax%s',
            self::COOKIE,
            $value,
            $extra,
            $this->secure ? '; secure' : '',
        );
    }
}
