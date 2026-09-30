import csv
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class CsvRecord:
    row_number: int
    start_line: int
    end_line: int
    cells: tuple[str, ...]


@dataclass(frozen=True)
class CsvDocument:
    headers: tuple[str, ...]
    records: tuple[CsvRecord, ...]


class CsvParseError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        line_number: int,
        expected_columns: int | None = None,
        actual_columns: int | None = None,
    ) -> None:
        super().__init__(message)
        self.line_number = line_number
        self.expected_columns = expected_columns
        self.actual_columns = actual_columns


@dataclass(frozen=True)
class TextRepairProposal:
    original: str
    proposed: str


@dataclass(frozen=True)
class OptionMatch:
    matched_options: tuple[str, ...]
    comment: str | None


def parse_csv_text(text: str) -> CsvDocument:
    if not text:
        raise CsvParseError("Il CSV è vuoto.", line_number=1)

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        headers = next(reader)
    except StopIteration as error:
        raise CsvParseError("Il CSV non contiene intestazioni.", line_number=1) from error
    except csv.Error as error:
        raise CsvParseError(
            f"Intestazione CSV non interpretabile: {error}",
            line_number=max(reader.line_num, 1),
        ) from error

    headers = _trim_cells(headers)
    if headers:
        headers[0] = headers[0].removeprefix("\ufeff")
    if not headers or not any(headers):
        raise CsvParseError("Il CSV non contiene intestazioni.", line_number=1)

    records: list[CsvRecord] = []
    row_number = 2
    while True:
        start_line = reader.line_num + 1
        try:
            cells = next(reader)
        except StopIteration:
            break
        except csv.Error as error:
            raise CsvParseError(
                f"Riga CSV non interpretabile: {error}",
                line_number=max(reader.line_num, start_line),
            ) from error

        if not cells:
            row_number += 1
            continue
        cells = _trim_cells(cells)
        if len(cells) != len(headers):
            raise CsvParseError(
                (
                    f"La riga {start_line} contiene {len(cells)} celle; "
                    f"ne sono attese {len(headers)}."
                ),
                line_number=start_line,
                expected_columns=len(headers),
                actual_columns=len(cells),
            )
        records.append(
            CsvRecord(
                row_number=row_number,
                start_line=start_line,
                end_line=reader.line_num,
                cells=tuple(cells),
            )
        )
        row_number += 1

    return CsvDocument(headers=tuple(headers), records=tuple(records))


def _trim_cells(cells: list[str]) -> list[str]:
    return [cell.strip() for cell in cells]


def propose_mojibake_repair(text: str) -> TextRepairProposal | None:
    if not any(marker in text for marker in ("Ã", "Â", "â€", "â€™", "â€œ")):
        return None

    for encoding in ("cp1252", "latin-1"):
        try:
            repaired = text.encode(encoding).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if repaired != text and not any(
            marker in repaired for marker in ("Ã", "Â", "â€", "â€™", "â€œ")
        ):
            return TextRepairProposal(original=text, proposed=repaired)

    # IMP-12: offre una proposta per le sequenze incomplete, senza applicarla ai dati.
    repaired = re.sub(r"Ã(?=\s|$)", "à", text)
    if repaired != text:
        return TextRepairProposal(original=text, proposed=repaired)
    return None


def match_song_options(
    cell_value: str, known_options: Sequence[str]
) -> OptionMatch:
    options = [option.strip() for option in known_options]
    if any(not option for option in options):
        raise ValueError("Le opzioni note non possono essere vuote.")

    remaining = cell_value.strip()
    ordered_options = sorted(options, key=len, reverse=True)
    matched: list[str] = []
    comments: list[str] = []

    while remaining:
        option = next(
            (
                candidate
                for candidate in ordered_options
                if remaining.startswith(candidate)
                and (
                    len(remaining) == len(candidate)
                    or remaining[len(candidate)] == ","
                )
            ),
            None,
        )
        if option is not None:
            matched.append(option)
            remaining = remaining[len(option) :].lstrip()
            if remaining.startswith(","):
                remaining = remaining[1:].lstrip()
            continue

        separator = remaining.find(", ")
        if separator < 0:
            comments.append(remaining)
            break
        comments.append(remaining[:separator].strip())
        remaining = remaining[separator + 2 :].lstrip()

    comment = ", ".join(part for part in comments if part) or None
    return OptionMatch(matched_options=tuple(matched), comment=comment)
