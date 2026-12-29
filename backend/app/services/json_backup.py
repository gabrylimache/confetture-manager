"""Export and restore a complete Confettura backup (BKP-1–BKP-4, A17)."""

import json

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AdminPreference,
    Application,
    ApplicationComment,
    Assignment,
    Confettura,
    FavoriteSong,
    Import as CsvImport,
    InstrumentSlot,
    Musician,
    PublishedSnapshot,
    Song,
)
from app.schemas.json_backup import (
    BACKUP_APP_VERSION,
    BACKUP_SCHEMA_VERSION,
    BackupAdminPreference,
    BackupApplication,
    BackupApplicationComment,
    BackupAssignment,
    BackupConfettura,
    BackupFavoriteSong,
    BackupImport,
    BackupMusician,
    BackupSlot,
    BackupSnapshot,
    BackupSong,
    ConfetturaBackup,
)


def export_confettura_backup(db: Session, confettura_id: int) -> ConfetturaBackup:
    confettura = db.get(Confettura, confettura_id)
    if confettura is None:
        raise LookupError("Confettura non trovata.")

    csv_import = db.scalar(
        select(CsvImport).where(CsvImport.confettura_id == confettura_id)
    )
    songs = list(
        db.scalars(
            select(Song)
            .where(Song.confettura_id == confettura_id)
            .order_by(Song.position, Song.id)
        )
    )
    musicians = list(
        db.scalars(
            select(Musician)
            .where(Musician.confettura_id == confettura_id)
            .order_by(Musician.id)
        )
    )
    song_ids = [row.id for row in songs]
    musician_ids = [row.id for row in musicians]
    slots = (
        list(
            db.scalars(
                select(InstrumentSlot)
                .where(InstrumentSlot.song_id.in_(song_ids))
                .order_by(
                    InstrumentSlot.song_id, InstrumentSlot.position, InstrumentSlot.id
                )
            )
        )
        if song_ids
        else []
    )
    slot_ids = [row.id for row in slots]

    def related_rows(model, *conditions):
        if not conditions:
            return []
        return list(db.scalars(select(model).where(*conditions).order_by(model.id)))

    applications = related_rows(
        Application,
        Application.musician_id.in_(musician_ids),
        Application.instrument_slot_id.in_(slot_ids),
    )
    comments = related_rows(
        ApplicationComment,
        ApplicationComment.musician_id.in_(musician_ids),
        ApplicationComment.song_id.in_(song_ids),
    )
    preferences = related_rows(
        AdminPreference,
        AdminPreference.musician_id.in_(musician_ids),
        AdminPreference.song_id.in_(song_ids),
    )
    favorites = related_rows(
        FavoriteSong,
        FavoriteSong.musician_id.in_(musician_ids),
        FavoriteSong.song_id.in_(song_ids),
    )
    assignments = related_rows(Assignment, Assignment.instrument_slot_id.in_(slot_ids))
    snapshots = list(
        db.scalars(
            select(PublishedSnapshot)
            .where(PublishedSnapshot.confettura_id == confettura_id)
            .order_by(PublishedSnapshot.published_at, PublishedSnapshot.id)
        )
    )

    return ConfetturaBackup(
        schema_version=BACKUP_SCHEMA_VERSION,
        app_version=BACKUP_APP_VERSION,
        confettura=BackupConfettura.model_validate(confettura, from_attributes=True),
        imports=(
            [BackupImport.model_validate(csv_import, from_attributes=True)]
            if csv_import is not None
            else []
        ),
        songs=[BackupSong.model_validate(row, from_attributes=True) for row in songs],
        slots=[BackupSlot.model_validate(row, from_attributes=True) for row in slots],
        musicians=[
            BackupMusician.model_validate(row, from_attributes=True)
            for row in musicians
        ],
        applications=[
            BackupApplication.model_validate(row, from_attributes=True)
            for row in applications
        ],
        application_comments=[
            BackupApplicationComment.model_validate(row, from_attributes=True)
            for row in comments
        ],
        admin_preferences=[
            BackupAdminPreference.model_validate(row, from_attributes=True)
            for row in preferences
        ],
        favorite_songs=[
            BackupFavoriteSong.model_validate(row, from_attributes=True)
            for row in favorites
        ],
        assignments=[
            BackupAssignment.model_validate(row, from_attributes=True)
            for row in assignments
        ],
        published_snapshots=[
            BackupSnapshot.model_validate(row, from_attributes=True)
            for row in snapshots
        ],
    )


def _remap_snapshot_musicians(snapshot_json: str, musician_ids: dict[int, int]) -> str:
    value = json.loads(snapshot_json)
    for song in value.get("songs", []):
        for slot in song.get("slots", []):
            old_id = slot.get("assignee_id")
            if old_id is not None:
                if old_id not in musician_ids:
                    raise ValueError(
                        "Uno snapshot riferisce un musicista non incluso nel backup."
                    )
                slot["assignee_id"] = musician_ids[old_id]
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def import_confettura_backup(
    db: Session,
    backup: ConfetturaBackup,
    name_override: str | None = None,
) -> Confettura:
    source = backup.confettura
    new_name = (name_override or source.name).strip()
    if not new_name:
        raise ValueError("Il nome della Confettura non può essere vuoto.")
    if len(new_name) > 200:
        raise ValueError("Il nome della Confettura non può superare 200 caratteri.")
    if db.scalar(select(Confettura.id).where(Confettura.name == new_name)) is not None:
        raise FileExistsError(
            "Esiste già una Confettura con questo nome. Scegli un nome alternativo."
        )
    if (
        source.is_public_current
        and db.scalar(
            select(Confettura.id).where(Confettura.is_public_current.is_(True))
        )
        is not None
    ):
        raise FileExistsError(
            "Esiste già una Confettura pubblica corrente. Disattivala prima di importare."
        )

    confettura = Confettura(
        name=new_name,
        event_date=source.event_date,
        form_url=source.form_url,
        playlist_url=source.playlist_url,
        is_public_current=source.is_public_current,
        voting_open=source.voting_open,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )
    db.add(confettura)
    try:
        db.flush()
        import_ids: dict[int, int] = {}
        if backup.imports:
            item = backup.imports[0]
            row = CsvImport(
                confettura_id=confettura.id,
                form_structure_json=item.form_structure_json,
                structure_imported_at=item.structure_imported_at,
                csv_filename=item.csv_filename,
                csv_sha256=item.csv_sha256,
                original_csv_text=item.original_csv_text,
                working_csv_text=item.working_csv_text,
                mapping_json=item.mapping_json,
                csv_imported_at=item.csv_imported_at,
                validated_at=item.validated_at,
            )
            db.add(row)
            db.flush()
            import_ids[item.id] = row.id

        song_ids: dict[int, int] = {}
        for item in backup.songs:
            row = Song(
                confettura_id=confettura.id,
                source_item_id=item.source_item_id,
                title=item.title,
                position=item.position,
                tonality=item.tonality,
                public_notes=item.public_notes,
                admin_notes=item.admin_notes,
                almost_rule=item.almost_rule,
                is_hidden=item.is_hidden,
                is_admin_validated=item.is_admin_validated,
                proposal_status=item.proposal_status,
                link=item.link,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
            db.add(row)
            db.flush()
            song_ids[item.id] = row.id

        slot_ids: dict[int, int] = {}
        for item in backup.slots:
            row = InstrumentSlot(
                song_id=song_ids[item.song_id],
                source_option_label=item.source_option_label,
                display_name=item.display_name,
                family=item.family,
                is_vocal=item.is_vocal,
                is_required=item.is_required,
                position=item.position,
                admin_notes=item.admin_notes,
            )
            db.add(row)
            db.flush()
            slot_ids[item.id] = row.id

        musician_ids: dict[int, int] = {}
        for item in backup.musicians:
            row = Musician(
                confettura_id=confettura.id,
                csv_import_id=(
                    import_ids[item.csv_import_id]
                    if item.csv_import_id is not None
                    else None
                ),
                full_name=item.full_name,
                short_name=item.short_name,
                email=item.email,
                declared_instruments_raw=item.declared_instruments_raw,
                max_songs=item.max_songs,
                suggested_song_limit=item.suggested_song_limit,
                is_organizer=item.is_organizer,
                admin_notes=item.admin_notes,
                general_comment=item.general_comment,
                voted_at=item.voted_at,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
            db.add(row)
            db.flush()
            musician_ids[item.id] = row.id

        for item in backup.songs:
            if item.proposed_by_musician_id is not None:
                db.get(Song, song_ids[item.id]).proposed_by_musician_id = musician_ids[
                    item.proposed_by_musician_id
                ]

        db.add_all(
            [
                Application(
                    musician_id=musician_ids[item.musician_id],
                    instrument_slot_id=slot_ids[item.instrument_slot_id],
                    source=item.source,
                    created_at=item.created_at,
                )
                for item in backup.applications
            ]
        )
        db.add_all(
            [
                ApplicationComment(
                    musician_id=musician_ids[item.musician_id],
                    song_id=song_ids[item.song_id],
                    text=item.text,
                )
                for item in backup.application_comments
            ]
        )
        db.add_all(
            [
                AdminPreference(
                    musician_id=musician_ids[item.musician_id],
                    song_id=song_ids[item.song_id],
                )
                for item in backup.admin_preferences
            ]
        )
        db.add_all(
            [
                FavoriteSong(
                    musician_id=musician_ids[item.musician_id],
                    song_id=song_ids[item.song_id],
                )
                for item in backup.favorite_songs
            ]
        )
        db.add_all(
            [
                Assignment(
                    instrument_slot_id=slot_ids[item.instrument_slot_id],
                    musician_id=musician_ids[item.musician_id],
                    is_locked=item.is_locked,
                    reason=item.reason,
                    created_at=item.created_at,
                    updated_at=item.updated_at,
                )
                for item in backup.assignments
            ]
        )
        for item in backup.published_snapshots:
            db.add(
                PublishedSnapshot(
                    confettura_id=confettura.id,
                    kind=item.kind,
                    schema_version=item.schema_version,
                    snapshot_json=_remap_snapshot_musicians(
                        item.snapshot_json, musician_ids
                    ),
                    published_at=item.published_at,
                )
            )
        db.commit()
    except (IntegrityError, KeyError, ValueError):
        db.rollback()
        raise

    db.refresh(confettura)
    return confettura


def export_json_filename(name: str) -> str:
    safe_name = "".join(
        "_" if character in '<>:"/\\|?*' or ord(character) < 32 else character
        for character in name
    ).strip(" .")
    return f"Confettura_{safe_name or 'backup'}.json"


def backup_json_bytes(backup: ConfetturaBackup) -> bytes:
    return backup.model_dump_json(indent=2).encode("utf-8")


def json_content_disposition(filename: str) -> str:
    from urllib.parse import quote

    ascii_name = filename.encode("ascii", "replace").decode("ascii")
    ascii_name = ascii_name.replace("?", "_").replace('"', "_")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
