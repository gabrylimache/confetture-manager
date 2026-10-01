"""Candidate ranking shared by the assignment phases (ALG-1, ALG-2)."""

from __future__ import annotations

from fractions import Fraction
from typing import Protocol


class RankedMusician(Protocol):
    musician_id: str
    reliability: float
    preferred_song_ids: tuple[str, ...]


def candidate_rank(
    musician: RankedMusician,
    song_id: str,
    *,
    load: int,
    apps: int,
    alternatives: int,
    floor: int,
) -> tuple[bool, bool, int, Fraction, int, float]:
    """Restituisce K1–K6 nell'ordine normativo, senza spareggi impliciti (ALG-2)."""
    fill = Fraction(load, apps) if apps else Fraction(0, 1)
    return (
        song_id in musician.preferred_song_ids,
        load < min(apps, floor),
        -load,
        -fill,
        -alternatives,
        musician.reliability,
    )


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
    ranked = [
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
    best_rank = max(rank for rank, _ in ranked)
    return [musician_id for rank, musician_id in ranked if rank == best_rank]
