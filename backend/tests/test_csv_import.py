from pathlib import Path

import pytest

from app.services.csv_import import (
    CsvParseError,
    match_song_options,
    parse_csv_text,
    propose_mojibake_repair,
)


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


def test_parse_realistic_responses_fixture_trims_cells_and_preserves_values() -> None:
    source = (FIXTURES / "responses.realistic.csv").read_text(encoding="utf-8")

    document = parse_csv_text(source)

    assert document.headers[0] == "Informazioni cronologiche"
    assert document.headers[5] == "SÃ¬, si puÃ²"
    header_repair = propose_mojibake_repair(document.headers[5])
    assert header_repair is not None
    assert header_repair.proposed == "Sì, si può"
    assert document.headers[5] == header_repair.original
    assert len(document.records) == 5
    assert document.records[0].cells[2] == "Basso, chitarra, piano ultra basilare"
    assert document.records[0].cells[4] == "Basso, Chitarra Ritmica, Chitarra 2, Cori"
    assert document.records[1].cells[5] == "Voce, Se possibile un semitono sotto"
    assert document.records[2].cells[2] == "Chitarra elettrica"
    assert document.records[4].cells[3] == "persona cinque"
    assert document.records[4].cells[-1] == (
        "se ci sono canzoni senza cantante dimmelo, magari riesco a farle io"
    )


def test_parse_supports_bom_quoted_commas_escaped_quotes_empty_cells_and_unicode() -> None:
    source = (
        '\ufeffNome,Commento,Vuoto\r\n'
        '"Persona, Uno","Ha detto ""ciao"", poi ha suonato è 🎵",\r\n'
        'Persona Due,"Prima riga\nseconda riga", \r\n'
    )

    document = parse_csv_text(source)

    assert document.headers == ("Nome", "Commento", "Vuoto")
    assert document.records[0].cells == (
        "Persona, Uno",
        'Ha detto "ciao", poi ha suonato è 🎵',
        "",
    )
    assert document.records[1].cells == (
        "Persona Due",
        "Prima riga\nseconda riga",
        "",
    )
    assert document.records[1].start_line == 3
    assert document.records[1].end_line == 4


def test_parse_rejects_broken_truncated_fixture_with_physical_line() -> None:
    source = (FIXTURES / "responses.broken-truncated.csv").read_text(
        encoding="utf-8"
    )

    with pytest.raises(CsvParseError, match="non interpretabile") as error:
        parse_csv_text(source)

    assert error.value.line_number == 6


def test_parse_rejects_rows_with_unexpected_column_counts() -> None:
    with pytest.raises(CsvParseError, match="contiene 3 celle") as error:
        parse_csv_text("Nome,Brano\nPersona Uno,Voce,Extra\n")

    assert error.value.line_number == 2
    assert error.value.expected_columns == 2
    assert error.value.actual_columns == 3


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("SÃ¬, si puÃ²", "Sì, si può"),
        ("CuccurucucÃ¹", "Cuccurucucù"),
        ("dignitÃ ", "dignità "),
        ("PassÃ ' Nu Guaio", "Passà ' Nu Guaio"),
    ],
)
def test_mojibake_repair_is_returned_as_a_proposal(
    source: str, expected: str
) -> None:
    proposal = propose_mojibake_repair(source)

    assert proposal is not None
    assert proposal.original == source
    assert proposal.proposed == expected
    assert source != expected


@pytest.mark.parametrize(
    "source",
    [
        "Voce",
        "si",
        "Cuccurucucù",
        "Un testo normale",
    ],
)
def test_mojibake_repair_does_not_propose_changes_without_corruption(
    source: str,
) -> None:
    assert propose_mojibake_repair(source) is None


def test_option_matching_handles_multiple_known_song_specific_options() -> None:
    result = match_song_options(
        "Voce, Chitarra ritmica",
        ["Voce", "Chitarra ritmica"],
    )

    assert result.matched_options == ("Voce", "Chitarra ritmica")
    assert result.comment is None


def test_option_matching_prefers_longest_option_that_contains_a_comma() -> None:
    compound_option = "Chitarra Arpeggio, Chitarra 2 (opzionale)"

    result = match_song_options(
        compound_option,
        ["Chitarra Arpeggio", compound_option],
    )

    assert result.matched_options == (compound_option,)
    assert result.comment is None


def test_option_matching_keeps_unknown_text_as_song_specific_comment() -> None:
    result = match_song_options(
        "Voce, Se possibile un semitono sotto",
        ["Voce", "Chitarra ritmica"],
    )

    assert result.matched_options == ("Voce",)
    assert result.comment == "Se possibile un semitono sotto"


def test_option_matching_does_not_use_a_global_catalog_or_change_case() -> None:
    iris = match_song_options(
        "Chitarra 2 (Solo)",
        ["Chitarra 2 (Solo)", "Voce"],
    )
    other_song = match_song_options(
        "Chitarra 2 (Solo)",
        ["Chitarra 2", "Voce"],
    )

    assert iris.matched_options == ("Chitarra 2 (Solo)",)
    assert other_song.matched_options == ()
    assert other_song.comment == "Chitarra 2 (Solo)"


def test_option_matching_preserves_repeated_candidates_for_later_validation() -> None:
    result = match_song_options("Voce, Voce", ["Voce"])

    assert result.matched_options == ("Voce", "Voce")


def test_option_matching_rejects_empty_known_options() -> None:
    with pytest.raises(ValueError, match="non possono essere vuote"):
        match_song_options("Voce", [""])
