from dataclasses import dataclass


@dataclass(frozen=True)
class SlotFamilyProposal:
    family: str
    is_vocal: bool
    is_required: bool


def propose_slot_family(display_name: str) -> SlotFamilyProposal:
    normalized = display_name.casefold()

    if "cori" in normalized or "coro" in normalized:
        family, is_vocal = "Cori", True
    elif any(keyword in normalized for keyword in ("voce", "cant", "vocal")):
        family, is_vocal = "Voce", True
    elif "chitarr" in normalized:
        family, is_vocal = "Chitarra", False
    elif "batter" in normalized:
        family, is_vocal = "Batteria", False
    elif "bass" in normalized:
        family, is_vocal = "Basso", False
    elif any(
        keyword in normalized
        for keyword in ("tastier", "piano", "synth", "organo")
    ):
        family, is_vocal = "Tastiere", False
    elif "sax" in normalized:
        family, is_vocal = "Sax", False
    else:
        family, is_vocal = display_name, False

    return SlotFamilyProposal(
        family=family,
        is_vocal=is_vocal,
        is_required="opzional" not in normalized,
    )


def slot_family_for(display_name: str, family: str | None) -> SlotFamilyProposal:
    """Famiglia scelta dall'admin (suggerimento) oppure dedotta dal nome.

    Con una famiglia esplicita il nome è libero: "Chitarra acustica" creata dal
    suggerimento Chitarra resta nella famiglia Chitarra anche se rinominata.
    """
    from_name = propose_slot_family(display_name)
    if family is None:
        return from_name
    return SlotFamilyProposal(
        family=family,
        is_vocal=propose_slot_family(family).is_vocal,
        is_required=from_name.is_required,
    )
