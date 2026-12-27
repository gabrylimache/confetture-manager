"""Candidate ranking shared by the assignment phases (ALG-1, ALG-2)."""

from __future__ import annotations

from fractions import Fraction
from typing import Protocol

# Ordine normativo delle chiavi (docs/01-algoritmo.md §3). Nessuna chiave è un
# giudizio soggettivo sulla persona: l'affidabilità è stata rimossa.
Rank = tuple[bool, bool, bool, bool, int, Fraction, int, int]


class RankedMusician(Protocol):
    musician_id: str
    preferred_song_ids: tuple[str, ...]
    favorite_song_ids: tuple[str, ...]
    max_songs: int | None
    previous_load: int


def candidate_rank(
    musician: RankedMusician,
    song_id: str,
    *,
    load: int,
    apps: int,
    alternatives: int,
    floor: int,
) -> Rank:
    """Restituisce K1–K8 nell'ordine normativo, senza spareggi impliciti (ALG-2)."""
    fill = Fraction(load, apps) if apps else Fraction(0, 1)
    return (
        song_id in musician.preferred_song_ids,
        musician.max_songs is None or load < musician.max_songs,
        load < min(apps, floor),
        song_id in musician.favorite_song_ids,
        -load,
        -fill,
        -alternatives,
        -musician.previous_load,
    )


def _ranked(
    candidates: list[str],
    musicians: dict[str, RankedMusician],
    song_id: str,
    loads: dict[str, int],
    apps: dict[str, int],
    alternatives: dict[str, int],
    floor: int,
) -> list[tuple[Rank, str]]:
    return [
        (
            candidate_rank(
                musicians[musician_id],
                song_id,
                load=loads[musician_id],
                apps=apps[musician_id],
                alternatives=alternatives[musician_id],
                floor=floor,
            ),
            musician_id,
        )
        for musician_id in candidates
    ]


def top_candidates(
    candidates: list[str],
    musicians: dict[str, RankedMusician],
    song_id: str,
    loads: dict[str, int],
    apps: dict[str, int],
    alternatives: dict[str, int],
    floor: int,
) -> list[str]:
    """Restituisce tutti i candidati pari al primo posto, senza scegliere tra pari (ALG-2)."""
    ranked = _ranked(candidates, musicians, song_id, loads, apps, alternatives, floor)
    best_rank = max(rank for rank, _ in ranked)
    return [musician_id for rank, musician_id in ranked if rank == best_rank]


def decision_reason(
    winner: str,
    candidates: list[str],
    musicians: dict[str, RankedMusician],
    song_id: str,
    loads: dict[str, int],
    apps: dict[str, int],
    alternatives: dict[str, int],
    floor: int,
) -> str:
    """Spiega in una riga quale chiave ha separato il vincitore dal secondo (§3)."""
    ranked = _ranked(candidates, musicians, song_id, loads, apps, alternatives, floor)
    winner_rank = next(rank for rank, musician_id in ranked if musician_id == winner)
    others = [
        (rank, musician_id) for rank, musician_id in ranked if musician_id != winner
    ]
    if not others:
        return "Unico candidato disponibile."
    runner_rank, runner = max(others)
    key = next(
        index
        for index, (own, other) in enumerate(zip(winner_rank, runner_rank, strict=True))
        if own != other
    )
    w_load, r_load = loads[winner], loads[runner]
    if key == 0:
        return "Preferenza dell’admin per questo brano."
    if key == 1:
        return "Gli altri candidati hanno già raggiunto il loro massimo di brani."
    if key == 2:
        return f"Era sotto il minimo di {floor} brani ({w_load} assegnati)."
    if key == 3:
        return "Ha segnato «Ci tengo» su questo brano."
    if key == 4:
        return f"Meno brani assegnati: {w_load} contro {r_load}."
    if key == 5:
        return (
            "Quota più bassa di brani ottenuti: "
            f"{w_load}/{apps[winner]} contro {r_load}/{apps[runner]}."
        )
    if key == 6:
        return (
            "Meno alternative libere: "
            f"{alternatives[winner]} contro {alternatives[runner]}."
        )
    return (
        "Ha suonato meno nella Confettura precedente: "
        f"{musicians[winner].previous_load} contro {musicians[runner].previous_load} brani."
    )
