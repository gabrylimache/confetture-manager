<?php

declare(strict_types=1);

namespace App\Http;

/**
 * Validazione dei dati in ingresso con le stesse regole e gli stessi tipi di
 * errore di Pydantic v2 (modalità «lax», come FastAPI con un corpo JSON).
 *
 * Una regola è un array:
 *   type      str|int|bool|date|datetime|url|float|literal|list|object|any
 *   required  true se il campo non ha valore predefinito
 *   default   valore predefinito (se non richiesto)
 *   nullable  ammette null (tipo `X | None`)
 *   min_length / max_length   per str e list
 *   gt / ge / lt / le         per int
 *   values    valori ammessi per literal (error_type «enum» per gli Enum)
 *   items     regola degli elementi di una list
 *   fields    regole dei campi di un object annidato (con forbid_extra)
 *   validate  callable(valore): valore; lancia \InvalidArgumentException con
 *             il messaggio italiano, che diventa un errore «value_error»
 */
final class Schema
{
    /** @var list<array<string, mixed>> */
    private array $errors = [];

    /**
     * @param array<string, array<string, mixed>> $fields
     * @param list<string|int> $loc
     * @return array{0: array<string, mixed>, 1: list<string>} valori validati e campi presenti
     */
    public static function validate(mixed $data, array $fields, bool $forbidExtra = false, array $loc = ['body'], ?callable $after = null): array
    {
        $schema = new self();
        $result = $schema->object($data, $fields, $forbidExtra, $loc);
        if ($schema->errors === [] && $after !== null) {
            try {
                $result[0] = $after($result[0], $result[1]) ?? $result[0];
            } catch (\InvalidArgumentException $error) {
                $schema->error('value_error', $loc, 'Value error, ' . $error->getMessage(), $data);
            }
        }
        if ($schema->errors !== []) {
            throw new ValidationError($schema->errors);
        }

        return $result;
    }

    /**
     * Valida un singolo valore (parametri di percorso o di query).
     *
     * @param array<string, mixed> $rule
     * @param list<string|int> $loc
     */
    public static function value(mixed $value, array $rule, array $loc): mixed
    {
        $schema = new self();
        $result = $schema->field($value, $rule, $loc);
        if ($schema->errors !== []) {
            throw new ValidationError($schema->errors);
        }

        return $result;
    }

    /**
     * @param array<string, array<string, mixed>> $fields
     * @param list<string|int> $loc
     * @return array{0: array<string, mixed>, 1: list<string>}
     */
    private function object(mixed $data, array $fields, bool $forbidExtra, array $loc): array
    {
        if (!is_array($data) || ($data !== [] && array_is_list($data))) {
            $this->error('model_attributes_type', $loc, 'Input should be a valid dictionary or object to extract fields from', $data);

            return [[], []];
        }
        $values = [];
        $set = [];
        foreach ($fields as $name => $rule) {
            $here = [...$loc, $name];
            if (!array_key_exists($name, $data)) {
                if ($rule['required'] ?? !array_key_exists('default', $rule)) {
                    $this->error('missing', $here, 'Field required', $data);
                } else {
                    $values[$name] = $rule['default'] ?? null;
                }
                continue;
            }
            $set[] = $name;
            $values[$name] = $this->field($data[$name], $rule, $here);
        }
        if ($forbidExtra) {
            foreach (array_keys($data) as $key) {
                if (!array_key_exists((string) $key, $fields)) {
                    $this->error('extra_forbidden', [...$loc, (string) $key], 'Extra inputs are not permitted', $data[$key]);
                }
            }
        }

        return [$values, $set];
    }

    /**
     * @param array<string, mixed> $rule
     * @param list<string|int> $loc
     */
    private function field(mixed $value, array $rule, array $loc): mixed
    {
        if ($value === null && ($rule['nullable'] ?? false)) {
            return null;
        }
        $before = count($this->errors);
        $result = match ($rule['type']) {
            'str' => $this->str($value, $rule, $loc),
            'int' => $this->int($value, $rule, $loc),
            'float' => $this->float($value, $loc),
            'bool' => $this->bool($value, $loc),
            'date' => $this->date($value, $loc),
            'datetime' => $this->datetime($value, $loc),
            'url' => $this->url($value, $loc),
            'literal' => $this->literal($value, $rule, $loc),
            'list' => $this->list($value, $rule, $loc),
            'object' => $this->nested($value, $rule, $loc),
            'any' => $value,
        };
        if (count($this->errors) === $before && isset($rule['validate'])) {
            try {
                $result = ($rule['validate'])($result);
            } catch (\InvalidArgumentException $error) {
                $this->error('value_error', $loc, 'Value error, ' . $error->getMessage(), $value);
            }
        }

        return $result;
    }

    /**
     * Oggetto annidato con eventuale controllo finale (model_validator «after»).
     *
     * @param array<string, mixed> $rule
     * @param list<string|int> $loc
     * @return array<string, mixed>|null
     */
    private function nested(mixed $value, array $rule, array $loc): ?array
    {
        $before = count($this->errors);
        [$values, $set] = $this->object($value, $rule['fields'], $rule['forbid_extra'] ?? false, $loc);
        if (count($this->errors) !== $before) {
            return null;
        }
        if (isset($rule['after'])) {
            try {
                $values = ($rule['after'])($values, $set) ?? $values;
            } catch (\InvalidArgumentException $error) {
                $this->error('value_error', $loc, 'Value error, ' . $error->getMessage(), $value);

                return null;
            }
        }

        return $values;
    }

    /** @param list<string|int> $loc */
    private function str(mixed $value, array $rule, array $loc): ?string
    {
        if (!is_string($value)) {
            $this->error('string_type', $loc, 'Input should be a valid string', $value);

            return null;
        }
        $length = mb_strlen($value);
        if (isset($rule['min_length']) && $length < $rule['min_length']) {
            $n = $rule['min_length'];
            $this->error('string_too_short', $loc, "String should have at least $n character" . ($n === 1 ? '' : 's'), $value, ['min_length' => $n]);

            return null;
        }
        if (isset($rule['max_length']) && $length > $rule['max_length']) {
            $n = $rule['max_length'];
            $this->error('string_too_long', $loc, "String should have at most $n character" . ($n === 1 ? '' : 's'), $value, ['max_length' => $n]);

            return null;
        }

        return $value;
    }

    /** @param list<string|int> $loc */
    private function int(mixed $value, array $rule, array $loc): ?int
    {
        if (is_bool($value)) {
            $this->error('int_type', $loc, 'Input should be a valid integer', $value);

            return null;
        }
        if (is_float($value)) {
            if (floor($value) !== $value || !is_finite($value)) {
                $this->error('int_from_float', $loc, 'Input should be a valid integer, got a number with a fractional part', $value);

                return null;
            }
            $value = (int) $value;
        } elseif (is_string($value)) {
            $trimmed = trim($value);
            if (preg_match('/^[+-]?\d+(\.0*)?$/', $trimmed) !== 1) {
                $this->error('int_parsing', $loc, 'Input should be a valid integer, unable to parse string as an integer', $value);

                return null;
            }
            $value = (int) $trimmed;
        } elseif (!is_int($value)) {
            $this->error('int_type', $loc, 'Input should be a valid integer', $value);

            return null;
        }
        foreach (['gt' => 'greater_than', 'ge' => 'greater_than_equal', 'lt' => 'less_than', 'le' => 'less_than_equal'] as $key => $type) {
            if (!isset($rule[$key])) {
                continue;
            }
            $limit = $rule[$key];
            $ok = match ($key) {
                'gt' => $value > $limit, 'ge' => $value >= $limit, 'lt' => $value < $limit, 'le' => $value <= $limit,
            };
            if (!$ok) {
                $words = ['gt' => 'greater than', 'ge' => 'greater than or equal to', 'lt' => 'less than', 'le' => 'less than or equal to'][$key];
                $this->error($type, $loc, "Input should be $words $limit", $value, [$key => $limit]);

                return null;
            }
        }

        return $value;
    }

    /** @param list<string|int> $loc */
    private function float(mixed $value, array $loc): ?float
    {
        if (is_int($value) || is_float($value)) {
            return (float) $value;
        }
        if (is_string($value) && is_numeric(trim($value))) {
            return (float) trim($value);
        }
        $this->error(is_string($value) ? 'float_parsing' : 'float_type', $loc, is_string($value) ? 'Input should be a valid number, unable to parse string as a number' : 'Input should be a valid number', $value);

        return null;
    }

    /** @param list<string|int> $loc */
    private function bool(mixed $value, array $loc): ?bool
    {
        if (is_bool($value)) {
            return $value;
        }
        if (is_int($value) && ($value === 0 || $value === 1)) {
            return $value === 1;
        }
        if (is_float($value) && ($value === 0.0 || $value === 1.0)) {
            return $value === 1.0;
        }
        if (is_string($value)) {
            $lower = strtolower(trim($value));
            if (in_array($lower, ['1', 'on', 't', 'true', 'y', 'yes'], true)) {
                return true;
            }
            if (in_array($lower, ['0', 'off', 'f', 'false', 'n', 'no'], true)) {
                return false;
            }
            $this->error('bool_parsing', $loc, 'Input should be a valid boolean, unable to interpret input', $value);

            return null;
        }
        $this->error(is_int($value) || is_float($value) ? 'bool_parsing' : 'bool_type', $loc, is_int($value) || is_float($value) ? 'Input should be a valid boolean, unable to interpret input' : 'Input should be a valid boolean', $value);

        return null;
    }

    /**
     * Data e ora ISO 8601 come Pydantic. Restituisce il valore per MySQL
     * («Y-m-d H:i:s.u»): come SQLAlchemy su SQLite, il fuso viene scartato
     * senza conversione.
     *
     * @param list<string|int> $loc
     */
    private function datetime(mixed $value, array $loc): ?string
    {
        if (is_string($value) && preg_match('/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d{1,6})\d*)?)?(?:Z|z|[+-]\d{2}(?::?\d{2})?)?)?$/', $value, $m) === 1
            && checkdate((int) $m[2], (int) $m[3], (int) $m[1])
            && (int) ($m[4] ?? 0) < 24 && (int) ($m[5] ?? 0) < 60 && (int) ($m[6] ?? 0) < 60) {
            $micro = str_pad($m[7] ?? '', 6, '0');

            return sprintf('%s-%s-%s %02d:%02d:%02d.%s', $m[1], $m[2], $m[3], (int) ($m[4] ?? 0), (int) ($m[5] ?? 0), (int) ($m[6] ?? 0), $micro);
        }
        $this->error(is_string($value) ? 'datetime_from_date_parsing' : 'datetime_type', $loc, is_string($value) ? 'Input should be a valid datetime or date' : 'Input should be a valid datetime', $value);

        return null;
    }

    /** @param list<string|int> $loc */
    private function date(mixed $value, array $loc): ?string
    {
        if (is_string($value) && preg_match('/^(\d{4})-(\d{2})-(\d{2})$/', $value, $m) === 1 && checkdate((int) $m[2], (int) $m[3], (int) $m[1])) {
            return $value;
        }
        if (is_string($value) && preg_match('/^(\d{4})-(\d{2})-(\d{2})[T ]00:00(:00(\.0+)?)?(Z|[+-]00:?00)?$/', $value, $m) === 1 && checkdate((int) $m[2], (int) $m[3], (int) $m[1])) {
            return "$m[1]-$m[2]-$m[3]";
        }
        $this->error(is_string($value) ? 'date_from_datetime_parsing' : 'date_type', $loc, is_string($value) ? 'Input should be a valid date or datetime, invalid character in year' : 'Input should be a valid date', $value);

        return null;
    }

    /**
     * Come HttpUrl di Pydantic: solo http/https, host obbligatorio, host in
     * minuscolo, porta predefinita tolta, «/» come percorso minimo.
     *
     * @param list<string|int> $loc
     */
    private function url(mixed $value, array $loc): ?string
    {
        if (!is_string($value)) {
            $this->error('url_type', $loc, 'URL input should be a string or URL', $value);

            return null;
        }
        $normalized = self::normalizeUrl($value);
        if ($normalized === null) {
            $this->error('url_parsing', $loc, 'Input should be a valid URL, relative URL without a base', $value);

            return null;
        }
        if ($normalized === '') {
            $this->error('url_scheme', $loc, "URL scheme should be 'http' or 'https'", $value);

            return null;
        }
        if (strlen($normalized) > 2083) {
            $this->error('url_too_long', $loc, 'URL should have at most 2083 characters', $value, ['max_length' => 2083]);

            return null;
        }

        return $normalized;
    }

    /** @return string|null null se non è un URL, '' se lo schema non è http/https */
    public static function normalizeUrl(string $value): ?string
    {
        $value = trim($value);
        if (preg_match('/^([a-zA-Z][a-zA-Z0-9+.-]*):/', $value, $scheme) !== 1) {
            return null;
        }
        $schemeName = strtolower($scheme[1]);
        if (!in_array($schemeName, ['http', 'https'], true)) {
            return '';
        }
        $parts = parse_url($value);
        if ($parts === false || !isset($parts['host']) || $parts['host'] === '') {
            return null;
        }
        $url = $schemeName . '://';
        if (isset($parts['user'])) {
            $url .= $parts['user'] . (isset($parts['pass']) ? ':' . $parts['pass'] : '') . '@';
        }
        $url .= strtolower($parts['host']);
        if (isset($parts['port']) && !($schemeName === 'http' && $parts['port'] === 80) && !($schemeName === 'https' && $parts['port'] === 443)) {
            $url .= ':' . $parts['port'];
        }
        $path = $parts['path'] ?? '';
        $url .= $path === '' ? '/' : str_replace(' ', '%20', $path);
        if (isset($parts['query'])) {
            $url .= '?' . str_replace(' ', '%20', $parts['query']);
        }
        if (isset($parts['fragment'])) {
            $url .= '#' . str_replace(' ', '%20', $parts['fragment']);
        }

        return $url;
    }

    /** @param list<string|int> $loc */
    private function literal(mixed $value, array $rule, array $loc): mixed
    {
        if (in_array($value, $rule['values'], true)) {
            return $value;
        }
        $expected = implode(' or ', array_map(static fn ($v): string => "'" . $v . "'", $rule['values']));
        if (count($rule['values']) > 2) {
            $quoted = array_map(static fn ($v): string => "'" . $v . "'", $rule['values']);
            $last = array_pop($quoted);
            $expected = implode(', ', $quoted) . ' or ' . $last;
        }
        $this->error($rule['error_type'] ?? 'literal_error', $loc, "Input should be $expected", $value, ['expected' => $expected]);

        return null;
    }

    /** @param list<string|int> $loc */
    private function list(mixed $value, array $rule, array $loc): ?array
    {
        if (!is_array($value) || ($value !== [] && !array_is_list($value))) {
            $this->error('list_type', $loc, 'Input should be a valid list', $value);

            return null;
        }
        $count = count($value);
        if (isset($rule['min_length']) && $count < $rule['min_length']) {
            $n = $rule['min_length'];
            $this->error('too_short', $loc, "List should have at least $n item" . ($n === 1 ? '' : 's') . " after validation, not $count", $value, ['field_type' => 'List', 'min_length' => $n, 'actual_length' => $count]);

            return null;
        }
        if (isset($rule['max_length']) && $count > $rule['max_length']) {
            $n = $rule['max_length'];
            $this->error('too_long', $loc, "List should have at most $n item" . ($n === 1 ? '' : 's') . " after validation, not $count", $value, ['field_type' => 'List', 'max_length' => $n, 'actual_length' => $count]);

            return null;
        }
        $result = [];
        foreach ($value as $index => $item) {
            $result[] = $this->field($item, $rule['items'], [...$loc, $index]);
        }

        return $result;
    }

    /**
     * @param list<string|int> $loc
     * @param array<string, mixed>|null $ctx
     */
    private function error(string $type, array $loc, string $msg, mixed $input, ?array $ctx = null): void
    {
        $error = ['type' => $type, 'loc' => $loc, 'msg' => $msg, 'input' => $input];
        if ($ctx !== null) {
            $error['ctx'] = $ctx;
        }
        $this->errors[] = $error;
    }
}
