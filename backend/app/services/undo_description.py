"""Dice in italiano che cosa annulla un passo di Undo (richiesta 2027-01-01).

Confronta lo stato attuale con quello salvato prima dell'operazione. Stessi
testi di `php/src/Domain/UndoDescription.php`.
"""

from __future__ import annotations

State = dict[str, list[dict[str, object]]]

SONG_FIELDS = {
    "title": "titolo",
    "tonality": "tonalità",
    "public_notes": "note pubbliche",
    "admin_notes": "note admin",
    "is_hidden": "visibilità",
}
SLOT_FIELDS = {
    "display_name": "nome",
    "admin_notes": "note",
    "is_required": "obbligatorio/facoltativo",
}


def _join(items: list[str]) -> str:
    if len(items) > 3:
        return f"{', '.join(items[:3])} e altri {len(items) - 3}"
    return ", ".join(items)


def describe_undo(
    action: str,
    current: State,
    previous: State,
    musicians: dict[int, str],
    added_slots: list[dict[str, object]],
    kept_slots: list[dict[str, object]],
    removed_applications: list[tuple[int, int]],
) -> str:
    songs = {item["id"]: item for item in current["songs"]}
    slots = {item["id"]: item for item in current["slots"]}

    def title(song_id: object) -> str:
        return f"«{songs[song_id]['title']}»"

    def place(slot_id: object) -> str:
        slot = slots[slot_id]
        return f"{slot['display_name']} in {title(slot['song_id'])}"

    before = {item["instrument_slot_id"]: item for item in previous["assignments"]}
    after = {item["instrument_slot_id"]: item for item in current["assignments"]}

    def who(assignment: dict[str, object] | None) -> str | None:
        return musicians[assignment["musician_id"]] if assignment else None

    changed = [
        slot_id
        for slot_id in slots
        if who(before.get(slot_id)) != who(after.get(slot_id))
    ]
    locks = [
        slot_id
        for slot_id in slots
        if slot_id in before
        and slot_id in after
        and before[slot_id]["is_locked"] != after[slot_id]["is_locked"]
    ]

    if action in {"algorithm_run", "resolve_ties"}:
        label = (
            "esecuzione dell'algoritmo"
            if action == "algorithm_run"
            else "sorteggio dei pareggi"
        )
        count = (
            "1 assegnazione cambiata"
            if len(changed) == 1
            else f"{len(changed)} assegnazioni cambiate"
        )
        return f"{label} ({count})"
    if action in {"assignment", "unassign", "assignment_move"} and changed:
        if action == "assignment_move":
            return f"spostamento tra {_join([place(item) for item in changed])}"
        slot_id = changed[0]
        old, new = who(before.get(slot_id)), who(after.get(slot_id))
        if new is None:
            return f"rimozione di {old} da {place(slot_id)}"
        if old is None:
            return f"assegnazione di {new} a {place(slot_id)}"
        return f"sostituzione di {old} con {new} a {place(slot_id)}"
    if action == "assignment_lock" and locks:
        slot_id = locks[0]
        label = "blocco" if after[slot_id]["is_locked"] else "sblocco"
        return f"{label} di {who(after[slot_id])} a {place(slot_id)}"
    if action == "lock_complete_songs":
        return f"blocco delle assegnazioni dei brani completi ({len(locks)})"
    if action == "application_create" and removed_applications:
        slot_id, musician_id = removed_applications[0]
        return f"candidatura di {musicians[musician_id]} a {place(slot_id)}"
    if action == "slot_create" and added_slots:
        names = _join([str(item["display_name"]) for item in added_slots])
        text = f"aggiunta di {names} in {title(added_slots[0]['song_id'])}"
        if kept_slots:
            kept = _join([str(item["display_name"]) for item in kept_slots])
            text += f". Resta {kept}: qualcuno si è già candidato"
        return text
    if action == "song_reorder":
        return "nuovo ordine dei brani"
    if action in {"song_update", "slot_update"}:
        kind, fields, now = (
            ("songs", SONG_FIELDS, songs)
            if action == "song_update"
            else ("slots", SLOT_FIELDS, slots)
        )
        for item in previous[kind]:
            row = now.get(item["id"])
            if row is None:
                continue
            names = [
                name for key, name in fields.items() if row.get(key) != item.get(key)
            ]
            if not names:
                continue
            target = title(item["id"]) if kind == "songs" else place(item["id"])
            if names == ["visibilità"]:
                return (
                    f"nascondi {target}, ora è di nuovo visibile"
                    if row["is_hidden"]
                    else f"mostra {target}, ora è di nuovo nascosto"
                )
            return f"modifica di {target} ({', '.join(names)})"
    return "ultima operazione"
