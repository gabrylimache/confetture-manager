from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Confettura, Import, InstrumentSlot, Song
from app.schemas.structure import (
    FamilySlotRead,
    FamilySlotsRead,
    FamilySlotsUpdate,
    InstrumentSlotRead,
    ManualSongCreate,
    SongRead,
    StructureImport,
    StructureStateRead,
)
from app.services.slot_families import propose_slot_family

router = APIRouter(prefix="/api/confetture", tags=["structure"])


def _get_confettura_or_404(db: Session, confettura_id: int) -> Confettura:
    confettura = db.get(Confettura, confettura_id)
    if confettura is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Confettura non trovata.",
        )
    return confettura


def _get_songs(db: Session, confettura_id: int) -> list[Song]:
    return list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura_id)
            .order_by(Song.position, Song.id)
        )
    )


def _serialize_song(db: Session, song: Song) -> SongRead:
    slots = db.scalars(
        select(InstrumentSlot)
        .where(InstrumentSlot.song_id == song.id)
        .order_by(InstrumentSlot.position, InstrumentSlot.id)
    )
    return SongRead(
        id=song.id,
        source_item_id=song.source_item_id,
        title=song.title,
        position=song.position,
        admin_notes=song.admin_notes,
        slots=[
            InstrumentSlotRead(
                id=slot.id,
                source_option_label=slot.source_option_label,
                display_name=slot.display_name,
                family=slot.family,
                is_vocal=slot.is_vocal,
                is_required=slot.is_required,
                position=slot.position,
            )
            for slot in slots
        ],
    )


def _get_family_slots(
    db: Session, confettura_id: int
) -> list[tuple[InstrumentSlot, Song]]:
    return list(
        db.execute(
            select(InstrumentSlot, Song)
            .join(Song, InstrumentSlot.song_id == Song.id)
            .where(Song.confettura_id == confettura_id)
            .order_by(Song.position, InstrumentSlot.position, InstrumentSlot.id)
        )
    )


def _serialize_family_slots(
    confettura_id: int, rows: list[tuple[InstrumentSlot, Song]]
) -> FamilySlotsRead:
    slots = []
    for slot, song in rows:
        proposal = propose_slot_family(slot.display_name)
        slots.append(
            FamilySlotRead(
                id=slot.id,
                song_id=song.id,
                song_title=song.title,
                display_name=slot.display_name,
                family=slot.family,
                is_vocal=slot.is_vocal,
                is_required=slot.is_required,
                suggested_family=proposal.family,
                suggested_is_vocal=proposal.is_vocal,
                suggested_is_required=proposal.is_required,
                position=slot.position,
            )
        )
    return FamilySlotsRead(confettura_id=confettura_id, slots=slots)


@router.get("/{confettura_id}/structure", response_model=StructureStateRead)
def get_structure(
    confettura_id: int, db: Session = Depends(get_db)
) -> StructureStateRead:
    _get_confettura_or_404(db, confettura_id)
    songs = _get_songs(db, confettura_id)
    form_import = db.scalar(
        select(Import).where(Import.confettura_id == confettura_id)
    )
    mode = (
        "form"
        if form_import and form_import.form_structure_json is not None
        else "manual"
        if songs
        else "empty"
    )
    return StructureStateRead(
        confettura_id=confettura_id,
        mode=mode,
        songs=[_serialize_song(db, song) for song in songs],
    )


@router.get("/{confettura_id}/families", response_model=FamilySlotsRead)
def get_families(
    confettura_id: int, db: Session = Depends(get_db)
) -> FamilySlotsRead:
    _get_confettura_or_404(db, confettura_id)
    return _serialize_family_slots(
        confettura_id, _get_family_slots(db, confettura_id)
    )


@router.patch("/{confettura_id}/families", response_model=FamilySlotsRead)
def update_families(
    confettura_id: int,
    payload: FamilySlotsUpdate,
    db: Session = Depends(get_db),
) -> FamilySlotsRead:
    _get_confettura_or_404(db, confettura_id)
    rows = _get_family_slots(db, confettura_id)
    slots_by_id = {slot.id: slot for slot, _song in rows}
    submitted_ids = {slot.id for slot in payload.slots}
    if submitted_ids != slots_by_id.keys():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La tabella deve contenere tutti e soli gli slot della Confettura.",
        )

    updates_by_id = {slot.id: slot for slot in payload.slots}
    for slot_id, slot in slots_by_id.items():
        update = updates_by_id[slot_id]
        slot.family = update.family
        slot.is_vocal = update.is_vocal
        slot.is_required = update.is_required
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Le famiglie non possono essere salvate.",
        ) from error

    return _serialize_family_slots(
        confettura_id, _get_family_slots(db, confettura_id)
    )


@router.post(
    "/{confettura_id}/form/structure",
    response_model=StructureStateRead,
    status_code=status.HTTP_201_CREATED,
)
def import_structure(
    confettura_id: int,
    payload: StructureImport,
    db: Session = Depends(get_db),
) -> StructureStateRead:
    _get_confettura_or_404(db, confettura_id)
    existing_import = db.scalar(
        select(Import).where(Import.confettura_id == confettura_id)
    )
    if existing_import or _get_songs(db, confettura_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La struttura di questa Confettura è già stata inizializzata.",
        )

    selected_ids = set(payload.selected_item_ids)
    selected_items = sorted(
        (
            item
            for item in payload.structure.items
            if item.item_id in selected_ids
        ),
        key=lambda item: item.index,
    )
    db.add(
        Import(
            confettura_id=confettura_id,
            form_structure_json=payload.structure.model_dump_json(),
            structure_imported_at=datetime.now(timezone.utc),
        )
    )
    try:
        for song_position, item in enumerate(selected_items):
            song = Song(
                confettura_id=confettura_id,
                source_item_id=item.item_id,
                title=item.title,
                position=song_position,
                public_notes="",
                admin_notes="",
                almost_rule="auto",
                is_hidden=False,
                is_admin_validated=False,
            )
            db.add(song)
            db.flush()
            for slot_position, choice in enumerate(item.choices):
                proposal = propose_slot_family(choice)
                db.add(
                    InstrumentSlot(
                        song_id=song.id,
                        source_option_label=choice,
                        display_name=choice,
                        family=proposal.family,
                        is_vocal=proposal.is_vocal,
                        is_required=proposal.is_required,
                        position=slot_position,
                        admin_notes="",
                    )
                )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La struttura non può essere importata per questa Confettura.",
        ) from error

    return get_structure(confettura_id, db)


@router.post(
    "/{confettura_id}/structure/manual-song",
    response_model=SongRead,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_song(
    confettura_id: int,
    payload: ManualSongCreate,
    db: Session = Depends(get_db),
) -> SongRead:
    _get_confettura_or_404(db, confettura_id)
    existing_import = db.scalar(
        select(Import).where(Import.confettura_id == confettura_id)
    )
    if existing_import and (
        existing_import.form_structure_json is not None
        or existing_import.csv_sha256 is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Non è possibile aggiungere brani manuali a una struttura importata.",
        )

    songs = _get_songs(db, confettura_id)
    song = Song(
        confettura_id=confettura_id,
        title=payload.title,
        position=max((item.position for item in songs), default=-1) + 1,
        public_notes="",
        admin_notes=payload.notes,
        almost_rule="auto",
        is_hidden=False,
        is_admin_validated=False,
    )
    db.add(song)
    db.flush()
    for position, slot_payload in enumerate(payload.slots):
        proposal = propose_slot_family(slot_payload.display_name)
        db.add(
            InstrumentSlot(
                song_id=song.id,
                source_option_label=None,
                display_name=slot_payload.display_name,
                family=proposal.family,
                is_vocal=proposal.is_vocal,
                is_required=proposal.is_required,
                position=position,
                admin_notes="",
            )
        )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Il brano non può essere aggiunto a questa Confettura.",
        ) from error
    db.refresh(song)
    return _serialize_song(db, song)
