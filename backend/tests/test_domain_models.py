from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AdminPreference,
    Application,
    ApplicationComment,
    Assignment,
    Confettura,
    Import,
    InstrumentSlot,
    Musician,
    PublishedSnapshot,
    Song,
    UndoState,
)


def test_deleting_confettura_cascades_to_all_domain_rows(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    _, test_session = auth_client
    with test_session() as db:
        confettura = Confettura(name="Festa", event_date=date(2026, 9, 30))
        other_confettura = Confettura(name="Altra festa", event_date=date(2026, 10, 1))
        db.add_all([confettura, other_confettura])
        db.flush()

        song = Song(
            confettura_id=confettura.id,
            title="Brano",
            position=0,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        musician = Musician(
            confettura_id=confettura.id,
            full_name="Musicista",
            declared_instruments_raw="Chitarra",
            admin_notes="",
        )
        db.add_all([song, musician])
        db.flush()

        slot = InstrumentSlot(
            song_id=song.id,
            display_name="Chitarra",
            family="corde",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="",
        )
        db.add_all(
            [
                Import(
                    confettura_id=confettura.id,
                    form_structure_json="{}",
                    structure_imported_at=datetime.now(timezone.utc),
                ),
                slot,
                PublishedSnapshot(
                    confettura_id=confettura.id,
                    kind="official",
                    schema_version=1,
                    snapshot_json="{}",
                    published_at=datetime.now(timezone.utc),
                ),
                UndoState(
                    confettura_id=confettura.id,
                    action_type="assign",
                    state_json="{}",
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                Application(
                    musician_id=musician.id,
                    instrument_slot_id=slot.id,
                    source="csv",
                ),
                ApplicationComment(
                    musician_id=musician.id, song_id=song.id, text="Commento"
                ),
                AdminPreference(musician_id=musician.id, song_id=song.id),
                Assignment(instrument_slot_id=slot.id, musician_id=musician.id),
            ]
        )
        db.commit()
        confettura_id = confettura.id
        other_confettura_id = other_confettura.id

        db.execute(delete(Confettura).where(Confettura.id == confettura_id))
        db.commit()

        for model in (
            Import,
            Song,
            InstrumentSlot,
            Musician,
            Application,
            ApplicationComment,
            AdminPreference,
            Assignment,
            PublishedSnapshot,
            UndoState,
        ):
            assert db.scalar(select(func.count()).select_from(model)) == 0
        assert db.get(Confettura, other_confettura_id) is not None


def test_domain_uniqueness_constraints_are_enforced(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    _, test_session = auth_client
    with test_session() as db:
        confettura = Confettura(name="Festa", event_date=date(2026, 9, 30))
        db.add(confettura)
        db.flush()
        db.commit()
        duplicate_name = Confettura(name="Festa", event_date=date(2026, 10, 1))
        db.add(duplicate_name)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        confettura = db.scalar(select(Confettura).where(Confettura.name == "Festa"))
        assert confettura is not None
        confettura.is_public_current = True
        db.commit()
        second_public = Confettura(
            name="Altra festa",
            event_date=date(2026, 10, 1),
            is_public_current=True,
        )
        db.add(second_public)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        confettura = db.scalar(select(Confettura).where(Confettura.name == "Festa"))
        assert confettura is not None
        song = Song(
            confettura_id=confettura.id,
            title="Brano",
            position=0,
            public_notes="",
            admin_notes="",
            almost_rule="auto",
            is_hidden=False,
            is_admin_validated=False,
        )
        musician = Musician(
            confettura_id=confettura.id,
            full_name="Musicista",
            declared_instruments_raw="Chitarra",
            admin_notes="",
        )
        duplicate_musician = Musician(
            confettura_id=confettura.id,
            full_name="Musicista",
            declared_instruments_raw="Voce",
            admin_notes="",
        )
        db.add_all([song, musician])
        db.flush()
        db.commit()
        db.add(duplicate_musician)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        confettura = db.scalar(select(Confettura).where(Confettura.name == "Festa"))
        assert confettura is not None
        song = db.scalar(select(Song).where(Song.title == "Brano"))
        musician = db.scalar(select(Musician).where(Musician.full_name == "Musicista"))
        assert song is not None and musician is not None
        slot = InstrumentSlot(
            song_id=song.id,
            display_name="Chitarra",
            family="corde",
            is_vocal=False,
            is_required=True,
            position=0,
            admin_notes="",
        )
        db.add(slot)
        db.flush()
        db.add(
            Application(
                musician_id=musician.id,
                instrument_slot_id=slot.id,
                source="csv",
            )
        )
        db.commit()
        db.add(
            Application(
                musician_id=musician.id,
                instrument_slot_id=slot.id,
                source="admin",
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        musician = db.scalar(select(Musician).where(Musician.full_name == "Musicista"))
        assert musician is not None
        db.add_all(
            [
                ApplicationComment(
                    musician_id=musician.id, song_id=song.id, text="Commento"
                ),
                AdminPreference(musician_id=musician.id, song_id=song.id),
            ]
        )
        db.commit()
        db.add(
            ApplicationComment(
                musician_id=musician.id, song_id=song.id, text="Duplicato"
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        musician = db.scalar(select(Musician).where(Musician.full_name == "Musicista"))
        assert musician is not None
        db.add(AdminPreference(musician_id=musician.id, song_id=song.id))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        musician = db.scalar(select(Musician).where(Musician.full_name == "Musicista"))
        assert musician is not None
        db.add(Assignment(instrument_slot_id=slot.id, musician_id=musician.id))
        db.commit()
        second_musician = Musician(
            confettura_id=confettura.id,
            full_name="Secondo musicista",
            declared_instruments_raw="Basso",
            admin_notes="",
        )
        db.add(second_musician)
        db.flush()
        db.add(Assignment(instrument_slot_id=slot.id, musician_id=second_musician.id))
        with pytest.raises(IntegrityError):
            db.flush()


def test_each_confettura_has_at_most_one_import(
    auth_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    _, test_session = auth_client
    with test_session() as db:
        confettura = Confettura(name="Festa import", event_date=date(2026, 9, 30))
        db.add(confettura)
        db.flush()
        db.add(
            Import(
                confettura_id=confettura.id,
                form_structure_json="{}",
                structure_imported_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

        db.add(
            Import(
                confettura_id=confettura.id,
                form_structure_json="{}",
                structure_imported_at=datetime.now(timezone.utc),
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
