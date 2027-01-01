<?php

declare(strict_types=1);

namespace App\Csv;

/**
 * Lettore CSV equivalente a csv.reader(io.StringIO(text, newline=""),
 * strict=True) di Python (dialetto «excel»): stessi record, stessi numeri di
 * riga (`line_num`) e stessi messaggi d'errore.
 */
final class CsvReader
{
    private const START_RECORD = 0;
    private const START_FIELD = 1;
    private const IN_FIELD = 2;
    private const IN_QUOTED_FIELD = 3;
    private const QUOTE_IN_QUOTED_FIELD = 4;
    private const EAT_CRNL = 5;
    private const FIELD_LIMIT = 131072;

    /** @var list<string> */
    private array $lines;
    private int $next = 0;
    public int $lineNum = 0;

    /** @var list<string> */
    private array $fields = [];
    private string $field = '';
    private int $fieldLength = 0;
    private int $state = self::START_RECORD;

    public function __construct(string $text)
    {
        // StringIO(newline=""): righe separate da \r\n, \r o \n, terminatore incluso.
        preg_match_all('/[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$/', $text, $matches);
        $this->lines = $matches[0];
    }

    /**
     * Prossimo record, null a fine file.
     *
     * @return list<string>|null
     * @throws \UnexpectedValueException con il messaggio di csv.Error
     */
    public function next(): ?array
    {
        $this->fields = [];
        $this->field = '';
        $this->fieldLength = 0;
        $this->state = self::START_RECORD;
        do {
            if ($this->next >= count($this->lines)) {
                if ($this->fieldLength !== 0 || $this->state === self::IN_QUOTED_FIELD) {
                    throw new \UnexpectedValueException('unexpected end of data');
                }

                return null;
            }
            $line = $this->lines[$this->next++];
            $this->lineNum++;
            foreach (mb_str_split($line) as $char) {
                $this->process($char);
            }
            $this->process(null);
        } while ($this->state !== self::START_RECORD);

        return $this->fields;
    }

    private function save(): void
    {
        $this->fields[] = $this->field;
        $this->field = '';
        $this->fieldLength = 0;
    }

    private function add(string $char): void
    {
        if ($this->fieldLength >= self::FIELD_LIMIT) {
            throw new \UnexpectedValueException('field larger than field limit (' . self::FIELD_LIMIT . ')');
        }
        $this->field .= $char;
        $this->fieldLength++;
    }

    /** Un carattere della riga; null è la fine riga (EOL). */
    private function process(?string $c): void
    {
        $newline = $c === "\n" || $c === "\r";
        switch ($this->state) {
            case self::START_RECORD:
                if ($c === null) {
                    return;
                }
                if ($newline) {
                    $this->state = self::EAT_CRNL;

                    return;
                }
                $this->state = self::START_FIELD;
                // no break
            case self::START_FIELD:
                if ($newline || $c === null) {
                    $this->save();
                    $this->state = $c === null ? self::START_RECORD : self::EAT_CRNL;
                } elseif ($c === '"') {
                    $this->state = self::IN_QUOTED_FIELD;
                } elseif ($c === ',') {
                    $this->save();
                } else {
                    $this->add($c);
                    $this->state = self::IN_FIELD;
                }

                return;
            case self::IN_FIELD:
                if ($newline || $c === null) {
                    $this->save();
                    $this->state = $c === null ? self::START_RECORD : self::EAT_CRNL;
                } elseif ($c === ',') {
                    $this->save();
                    $this->state = self::START_FIELD;
                } else {
                    $this->add($c);
                }

                return;
            case self::IN_QUOTED_FIELD:
                if ($c === null) {
                    return;
                }
                if ($c === '"') {
                    $this->state = self::QUOTE_IN_QUOTED_FIELD;
                } else {
                    $this->add($c);
                }

                return;
            case self::QUOTE_IN_QUOTED_FIELD:
                if ($c === '"') {
                    $this->add($c);
                    $this->state = self::IN_QUOTED_FIELD;
                } elseif ($c === ',') {
                    $this->save();
                    $this->state = self::START_FIELD;
                } elseif ($newline || $c === null) {
                    $this->save();
                    $this->state = $c === null ? self::START_RECORD : self::EAT_CRNL;
                } else {
                    throw new \UnexpectedValueException("',' expected after '\"'");
                }

                return;
            case self::EAT_CRNL:
                if ($newline) {
                    return;
                }
                if ($c === null) {
                    $this->state = self::START_RECORD;

                    return;
                }
                throw new \UnexpectedValueException("new-line character seen in unquoted field - do you need to open the file with newline=''?");
        }
    }

    /**
     * Come csv.writer(lineterminator="\r\n").writerows(rows) di Python.
     *
     * @param list<list<string>> $rows
     */
    public static function write(array $rows): string
    {
        $out = '';
        foreach ($rows as $row) {
            if (count($row) === 1 && $row[0] === '') {
                $out .= "\"\"\r\n";
                continue;
            }
            $out .= implode(',', array_map(static function (string $field): string {
                return strpbrk($field, ",\"\r\n") === false ? $field : '"' . str_replace('"', '""', $field) . '"';
            }, $row)) . "\r\n";
        }

        return $out;
    }
}
