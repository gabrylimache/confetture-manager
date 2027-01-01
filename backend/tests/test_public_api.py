"""Area utenti senza password (docs/06-area-utenti.md, fetta 1)."""

from datetime import date, datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Confettura, PublishedSnapshot, User
from app.routers.auth import password_hasher

Client = tuple[TestClient, sessionmaker[Session]]

SNAPSHOT_JSON = """{
  "confettura_name": "Serata di prova",
  "event_date": "2026-05-01",
  "songs": [
    {"position": 0, "title": "Primo brano", "tonality": null, "public_notes": "",
     "slots": [
       {"name": "Batteria", "assignee": "Zeta Rossi", "assignee_id": 7,
        "assignee_short_name": "Zeta R.", "state": "locked"},
       {"name": "Basso", "assignee": "anna Bianchi", "assignee_id": 3,
        "state": "tentative"},
       {"name": "Voce", "assignee": null, "state": "open"}
     ]}
  ]
}"""


def _select_user(client: TestClient, username: str) -> int:
    created = client.post("/api/public/users", json={"username": username})
    assert created.status_code == 201
    user_id = created.json()["id"]
    assert (
        client.post("/api/public/session", json={"user_id": user_id}).status_code == 200
    )
    return user_id


def test_users_are_listed_sorted_and_duplicates_rejected(auth_client: Client) -> None:
    client, _ = auth_client
    assert client.get("/api/public/users").json() == []

    assert (
        client.post("/api/public/users", json={"username": "  Gonza "}).status_code
        == 201
    )
    assert (
        client.post("/api/public/users", json={"username": "anna"}).status_code == 201
    )
    # D7: solo lo username identico è un doppione.
    assert (
        client.post("/api/public/users", json={"username": "gonza"}).status_code == 201
    )
    duplicate = client.post("/api/public/users", json={"username": "Gonza"})
    assert duplicate.status_code == 409
    assert client.post("/api/public/users", json={"username": "   "}).status_code == 422

    names = [user["username"] for user in client.get("/api/public/users").json()]
    assert names == ["anna", "Gonza", "gonza"]


def test_session_select_and_leave(auth_client: Client) -> None:
    client, _ = auth_client
    assert client.get("/api/public/session").json() == {"user": None}
    assert client.post("/api/public/session", json={"user_id": 999}).status_code == 404

    user_id = _select_user(client, "Simone")
    assert client.get("/api/public/session").json() == {
        "user": {"id": user_id, "username": "Simone"}
    }

    assert client.delete("/api/public/session").status_code == 204
    assert client.get("/api/public/session").json() == {"user": None}


def test_confetture_require_a_site_user(auth_client: Client) -> None:
    client, _ = auth_client
    assert client.get("/api/public/confetture").status_code == 401
    assert client.get("/api/public/confetture/1/setlist").status_code == 401
    assert client.get("/api/public/confetture/1/pdf").status_code == 401


def test_site_user_is_not_an_admin(auth_client: Client) -> None:
    client, _ = auth_client
    _select_user(client, "Simone")
    assert client.get("/api/confetture").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_confetture_list_and_archived_setlist(auth_client: Client) -> None:
    client, test_session = auth_client
    with test_session() as db:
        archived = Confettura(name="Serata di prova", event_date=date(2026, 5, 1))
        current = Confettura(
            name="Prossima", event_date=date(2026, 12, 1), is_public_current=True
        )
        db.add_all([archived, current])
        db.flush()
        db.add(
            PublishedSnapshot(
                confettura_id=archived.id,
                kind="official",
                schema_version=1,
                snapshot_json=SNAPSHOT_JSON,
                published_at=datetime(2026, 4, 30, 20, 0, tzinfo=timezone.utc),
            )
        )
        db.commit()
        archived_id, current_id = archived.id, current.id

    _select_user(client, "Simone")
    listed = client.get("/api/public/confetture").json()
    assert [(item["id"], item["status"], item["has_setlist"]) for item in listed] == [
        (current_id, "current", False),
        (archived_id, "archived", True),
    ]

    setlist = client.get(f"/api/public/confetture/{archived_id}/setlist")
    assert setlist.status_code == 200
    body = setlist.json()
    assert body["snapshot_kind"] == "official"
    assert body["published_at"] in ("2026-04-30T20:00:00Z", "2026-04-30T20:00:00+00:00")
    assert body["songs"][0]["slots"] == [
        {"display_name": "Batteria", "musician": "Zeta Rossi", "status": "locked"},
        {"display_name": "Basso", "musician": "anna Bianchi", "status": "tentative"},
        {"display_name": "Voce", "musician": None, "status": "open"},
    ]
    assert body["musicians"] == [
        {"id": 3, "name": "anna Bianchi"},
        {"id": 7, "name": "Zeta Rossi"},
    ]
    assert "assignee_id" not in setlist.text
    assert "short_name" not in setlist.text

    missing = client.get(f"/api/public/confetture/{current_id}/setlist")
    assert missing.status_code == 404


def _admin_login(client: TestClient, test_session: sessionmaker[Session]) -> None:
    with test_session() as db:
        db.add(
            User(
                username="admin",
                password_hash=password_hasher.hash("correct horse battery"),
            )
        )
        db.commit()
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "correct horse battery"},
    )
    assert response.status_code == 200


def test_marking_current_archives_the_previous_one(auth_client: Client) -> None:
    client, test_session = auth_client
    _admin_login(client, test_session)

    first = client.post(
        "/api/confetture",
        json={"name": "Prima", "event_date": "2026-01-01", "is_public_current": True},
    )
    assert first.status_code == 201
    second = client.post(
        "/api/confetture",
        json={"name": "Seconda", "event_date": "2026-02-01", "is_public_current": True},
    )
    assert second.status_code == 201

    third = client.post(
        "/api/confetture", json={"name": "Terza", "event_date": "2026-03-01"}
    )
    # D2: anche una archiviata si può ri-segnare come attuale.
    patched = client.patch(
        f"/api/confetture/{first.json()['id']}", json={"is_public_current": True}
    )
    assert patched.status_code == 200

    with test_session() as db:
        current = db.scalars(
            select(Confettura.name).where(Confettura.is_public_current.is_(True))
        ).all()
    assert current == ["Prima"]
    assert third.json()["is_public_current"] is False


# --- Fetta 2: form di voto interno ------------------------------------------


def _current_with_songs(test_session: sessionmaker[Session]) -> dict[str, int]:
    from app.models import InstrumentSlot, Song

    with test_session() as db:
        confettura = Confettura(
            name="Rock", event_date=date(2026, 12, 1), is_public_current=True
        )
        db.add(confettura)
        db.flush()
        ids: dict[str, int] = {"confettura": confettura.id}
        for position, (title, hidden, slots) in enumerate(
            [
                ("Heroes", False, [("Batteria", "Batteria"), ("Voce", "Voce")]),
                ("Dreams", False, [("Chitarra", "Chitarra")]),
                ("Nascosto", True, [("Basso", "Basso")]),
            ]
        ):
            song = Song(
                confettura_id=confettura.id,
                title=title,
                position=position,
                public_notes="",
                admin_notes="",
                almost_rule="auto",
                is_hidden=hidden,
                is_admin_validated=False,
            )
            db.add(song)
            db.flush()
            ids[title] = song.id
            for slot_position, (name, family) in enumerate(slots):
                slot = InstrumentSlot(
                    song_id=song.id,
                    display_name=name,
                    family=family,
                    is_vocal=family == "Voce",
                    is_required=True,
                    position=slot_position,
                    admin_notes="",
                )
                db.add(slot)
                db.flush()
                ids[f"{title}/{name}"] = slot.id
        db.commit()
    return ids


def test_ballot_shows_visible_songs_and_starts_unvoted(auth_client: Client) -> None:
    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _select_user(client, "Simone")

    ballot = client.get(f"/api/public/confetture/{ids['confettura']}/ballot").json()
    assert ballot["has_voted"] is False
    assert ballot["voting_open"] is True
    assert [song["title"] for song in ballot["songs"]] == ["Heroes", "Dreams"]
    # Le famiglie vengono solo dai brani mostrati nel form.
    assert ballot["families"] == ["Batteria", "Chitarra", "Voce"]


def test_ballot_submit_creates_musician_applications_and_is_additive(
    auth_client: Client,
) -> None:
    from app.models import Application, ApplicationComment, Musician

    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    user_id = _select_user(client, "Simone")
    url = f"/api/public/confetture/{ids['confettura']}/ballot"

    first = client.post(
        url,
        json={
            "declared_families": ["Batteria"],
            "declared_other": "Theremin",
            "general_comment": "Arrivo alle 21",
            "slot_ids": [ids["Heroes/Batteria"]],
            "notes": [{"song_id": ids["Heroes"], "text": " in G "}],
        },
    )
    assert first.status_code == 200
    body = first.json()
    assert body["has_voted"] is True
    assert body["declared_families"] == ["Batteria"]
    assert body["declared_other"] == "Theremin"
    assert body["songs"][0]["note"] == "in G"
    assert body["songs"][0]["slots"][0]["selected"] is True

    # F1: un secondo invio aggiunge ma non toglie nulla.
    second = client.post(
        url,
        json={
            "declared_families": ["Voce"],
            "general_comment": "altro testo",
            "slot_ids": [ids["Dreams/Chitarra"]],
            "notes": [{"song_id": ids["Heroes"], "text": "sovrascrivo"}],
        },
    )
    assert second.status_code == 200
    body = second.json()
    assert body["declared_families"] == ["Batteria", "Voce"]
    assert body["general_comment"] == "Arrivo alle 21"
    selected = [
        slot["id"]
        for song in body["songs"]
        for slot in song["slots"]
        if slot["selected"]
    ]
    assert selected == [ids["Heroes/Batteria"], ids["Dreams/Chitarra"]]
    assert body["songs"][0]["note"] == "in G"

    with test_session() as db:
        musician = db.scalars(select(Musician)).one()
        assert musician.site_user_id == user_id
        assert musician.full_name == "Simone"
        assert musician.declared_instruments_raw == "Batteria, Theremin, Voce"
        sources = db.scalars(select(Application.source)).all()
        assert sources == ["form", "form"]
        assert len(db.scalars(select(ApplicationComment)).all()) == 1


def test_ballot_empty_submit_counts_as_voted(auth_client: Client) -> None:
    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _select_user(client, "Simone")
    response = client.post(
        f"/api/public/confetture/{ids['confettura']}/ballot", json={}
    )
    assert response.status_code == 200
    assert response.json()["has_voted"] is True


def test_ballot_rejects_foreign_or_hidden_slots_and_unknown_families(
    auth_client: Client,
) -> None:
    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _select_user(client, "Simone")
    url = f"/api/public/confetture/{ids['confettura']}/ballot"
    assert (
        client.post(url, json={"slot_ids": [ids["Nascosto/Basso"]]}).status_code == 422
    )
    assert client.post(url, json={"slot_ids": [99999]}).status_code == 422
    assert client.post(url, json={"declared_families": ["Arpa"]}).status_code == 422
    assert client.get(url).json()["has_voted"] is False


def test_ballot_closed_or_archived(auth_client: Client) -> None:
    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _select_user(client, "Simone")
    url = f"/api/public/confetture/{ids['confettura']}/ballot"
    with test_session() as db:
        confettura = db.get(Confettura, ids["confettura"])
        confettura.voting_open = False
        db.commit()
    assert client.get(url).json()["voting_open"] is False
    assert client.post(url, json={}).status_code == 409

    with test_session() as db:
        db.get(Confettura, ids["confettura"]).is_public_current = False
        db.commit()
    assert client.get(url).status_code == 409


def test_ballot_links_existing_unlinked_musician(auth_client: Client) -> None:
    from app.models import Musician

    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    with test_session() as db:
        db.add(
            Musician(
                confettura_id=ids["confettura"],
                full_name="Simone",
                declared_instruments_raw="",
                admin_notes="",
            )
        )
        db.commit()
    user_id = _select_user(client, "Simone")
    url = f"/api/public/confetture/{ids['confettura']}/ballot"
    assert client.post(url, json={}).status_code == 200
    with test_session() as db:
        assert db.scalars(select(Musician.site_user_id)).all() == [user_id]


def test_overview_lists_candidates_counts_and_hides_private_data(
    auth_client: Client,
) -> None:
    from app.models import Assignment, InstrumentSlot

    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    url = f"/api/public/confetture/{ids['confettura']}"

    _select_user(client, "Bea")
    client.post(
        f"{url}/ballot",
        json={
            "slot_ids": [ids["Heroes/Voce"], ids["Dreams/Chitarra"]],
            "notes": [{"song_id": ids["Heroes"], "text": "nota privata"}],
        },
    )
    _select_user(client, "Ale")
    client.post(f"{url}/ballot", json={"slot_ids": [ids["Heroes/Voce"]]})
    from app.models import Musician

    with test_session() as db:
        bea = db.scalars(select(Musician).where(Musician.full_name == "Bea")).one()
        db.add(Assignment(instrument_slot_id=ids["Heroes/Voce"], musician_id=bea.id))
        db.get(InstrumentSlot, ids["Heroes/Batteria"]).is_required = True
        db.commit()

    response = client.get(f"{url}/overview")
    assert response.status_code == 200
    body = response.json()
    assert (body["voters"], body["singers"], body["players"]) == (2, 2, 1)
    heroes = body["songs"][0]
    assert heroes["title"] == "Heroes"
    batteria, voce = heroes["slots"]
    assert batteria["candidates"] == []
    # 06 §11.2: assegnata ma brano non completo né bloccato → tutti «proposto».
    assert heroes["confirmed"] is False
    assert voce["candidates"] == [
        {"name": "Ale", "is_me": True, "status": "proposed"},
        {"name": "Bea", "is_me": False, "status": "proposed"},
    ]
    assert [song["title"] for song in body["songs"]] == ["Heroes", "Dreams"]
    assert "nota privata" not in response.text

    # Obbligatori coperti e tutto bloccato: verde a chi è scelto, grigio agli altri.
    with test_session() as db:
        ale = db.scalars(select(Musician).where(Musician.full_name == "Ale")).one()
        db.add(
            Assignment(
                instrument_slot_id=ids["Heroes/Batteria"],
                musician_id=ale.id,
                is_locked=True,
            )
        )
        for assignment in db.scalars(select(Assignment)):
            assignment.is_locked = True
        db.commit()
    heroes = client.get(f"{url}/overview").json()["songs"][0]
    assert heroes["confirmed"] is True
    assert heroes["slots"][1]["candidates"] == [
        {"name": "Bea", "is_me": False, "status": "confirmed"},
        {"name": "Ale", "is_me": True, "status": "not_chosen"},
    ]


def test_overview_is_hidden_until_the_first_vote(auth_client: Client) -> None:
    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _select_user(client, "Simone")
    url = f"/api/public/confetture/{ids['confettura']}"
    blind = client.get(f"{url}/overview")
    assert blind.status_code == 403
    assert "Vota prima" in blind.json()["detail"]
    client.post(f"{url}/ballot", json={})
    assert client.get(f"{url}/overview").status_code == 200


def test_overview_only_for_current_confettura(auth_client: Client) -> None:
    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    with test_session() as db:
        db.get(Confettura, ids["confettura"]).is_public_current = False
        db.commit()
    _select_user(client, "Simone")
    response = client.get(f"/api/public/confetture/{ids['confettura']}/overview")
    assert response.status_code == 409


def test_ballot_favorites_are_limited_additive_and_need_an_instrument(
    auth_client: Client,
) -> None:
    from app.models import InstrumentSlot, Song

    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    with test_session() as db:
        for index in range(3):
            song = Song(
                confettura_id=ids["confettura"],
                title=f"Extra {index}",
                position=10 + index,
                public_notes="",
                admin_notes="",
                almost_rule="auto",
                is_hidden=False,
                is_admin_validated=False,
            )
            db.add(song)
            db.flush()
            slot = InstrumentSlot(
                song_id=song.id,
                display_name="Batteria",
                family="Batteria",
                is_vocal=False,
                is_required=True,
                position=0,
                admin_notes="",
            )
            db.add(slot)
            db.flush()
            ids[f"Extra {index}"] = song.id
            ids[f"Extra {index}/Batteria"] = slot.id
        db.commit()
    _select_user(client, "Simone")
    url = f"/api/public/confetture/{ids['confettura']}/ballot"

    # «Ci tengo» su un brano dove non si suona niente: rifiutato.
    rejected = client.post(url, json={"favorite_song_ids": [ids["Dreams"]]})
    assert rejected.status_code == 422
    assert "solo sui brani" in rejected.json()["detail"]

    all_slots = [
        ids["Heroes/Batteria"],
        ids["Dreams/Chitarra"],
        *(ids[f"Extra {index}/Batteria"] for index in range(3)),
    ]
    first = client.post(
        url,
        json={
            "slot_ids": all_slots,
            "favorite_song_ids": [ids["Heroes"], ids["Dreams"], ids["Extra 0"]],
            "max_songs": 3,
        },
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["max_favorites"] == 4
    assert body["max_songs"] == 3
    assert [song["title"] for song in body["songs"] if song["favorite"]] == [
        "Heroes",
        "Dreams",
        "Extra 0",
    ]

    # Due nuovi «Ci tengo» porterebbero a 5: rifiutato, niente salvato.
    too_many = client.post(
        url, json={"favorite_song_ids": [ids["Extra 1"], ids["Extra 2"]]}
    )
    assert too_many.status_code == 422
    assert "al massimo su 4" in too_many.json()["detail"]

    # Un invio senza max_songs (es. pulsante +) non lo azzera; i «Ci tengo»
    # già inviati non si possono togliere.
    plus = client.post(url, json={"favorite_song_ids": [ids["Extra 1"]]})
    assert plus.status_code == 200
    body = plus.json()
    assert body["max_songs"] == 3
    assert sum(song["favorite"] for song in body["songs"]) == 4

    # Il massimo si può cambiare o togliere.
    cleared = client.post(url, json={"max_songs": None})
    assert cleared.json()["max_songs"] is None


# --- Notifiche per l'admin (richiesta 2026-12-27) ----------------------------


def test_votes_and_additions_create_admin_notifications(auth_client: Client) -> None:
    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    # Il login admin azzera la sessione: prima l'admin, poi l'utente.
    _admin_login(client, test_session)
    _select_user(client, "Simone")
    url = f"/api/public/confetture/{ids['confettura']}/ballot"

    client.post(url, json={"slot_ids": [ids["Heroes/Batteria"]], "max_songs": 2})
    # Un invio senza novità non crea notifiche.
    client.post(url, json={"slot_ids": [ids["Heroes/Batteria"]], "max_songs": 2})
    client.post(
        url,
        json={
            "declared_families": ["Chitarra"],
            "slot_ids": [ids["Dreams/Chitarra"]],
            "favorite_song_ids": [ids["Dreams"]],
            "notes": [{"song_id": ids["Heroes"], "text": "  in   G  "}],
            "general_comment": "Arrivo tardi",
        },
    )

    listed = client.get("/api/notifications")
    assert listed.status_code == 200
    body = listed.json()
    assert body["unread_count"] == 2
    addition, first = body["items"]
    assert first["kind"] == "first_vote"
    assert first["musician_name"] == "Simone"
    assert first["confettura_name"] == "Rock"
    assert first["details"] == ["Batteria in «Heroes»", "Massimo brani: 2"]
    assert first["song_ids"] == [ids["Heroes"]]
    assert addition["kind"] == "addition"
    assert addition["details"] == [
        "Chitarra in «Dreams»",
        "Ci tengo: «Dreams»",
        "Nota su «Heroes»: in G",
        "Suona: Chitarra",
        "Commento: Arrivo tardi",
    ]
    assert addition["song_ids"] == sorted([ids["Heroes"], ids["Dreams"]])

    assert addition["unread_song_ids"] == addition["song_ids"]

    # Il pallino di un brano segna visto solo quel brano: la notifica resta da
    # leggere finché ha altri brani non visti.
    by_song = client.post("/api/notifications/read", json={"song_id": ids["Dreams"]})
    assert by_song.json() == {"marked": 0}
    body = client.get("/api/notifications").json()
    assert body["unread_count"] == 2
    assert body["items"][0]["unread_song_ids"] == [ids["Heroes"]]

    # Visto anche Heroes: entrambe le notifiche non hanno più brani da vedere.
    by_song = client.post("/api/notifications/read", json={"song_id": ids["Heroes"]})
    assert by_song.json() == {"marked": 2}
    body = client.get("/api/notifications").json()
    assert body["unread_count"] == 0
    assert all(item["unread_song_ids"] == [] for item in body["items"])

    assert client.post("/api/notifications/read", json={}).json() == {"marked": 0}

    # Dal pannello «Segna letta» chiude la notifica con tutti i suoi brani.
    client.post(url, json={"slot_ids": [ids["Heroes/Voce"]]})
    newest = client.get("/api/notifications").json()["items"][0]
    by_id = client.post(
        "/api/notifications/read", json={"notification_ids": [newest["id"]]}
    )
    assert by_id.json() == {"marked": 1}
    body = client.get("/api/notifications").json()
    assert body["unread_count"] == 0
    assert body["items"][0]["unread_song_ids"] == []

    client.post(url, json={"max_songs": None})
    assert client.get("/api/notifications").json()["items"][0]["details"] == [
        "Massimo brani tolto"
    ]
    assert client.post("/api/notifications/read", json={"all": True}).json() == {
        "marked": 1
    }


def test_notifications_require_admin(auth_client: Client) -> None:
    client, _test_session = auth_client
    assert client.get("/api/notifications").status_code == 401
    assert client.post("/api/notifications/read", json={"all": True}).status_code == 401


# --- Canzoni proposte (06 §11.3) ---------------------------------------------


def test_song_proposal_lifecycle(auth_client: Client) -> None:
    from app.models import Application, Assignment, InstrumentSlot, Musician, Song

    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _admin_login(client, test_session)
    base = f"/api/public/confetture/{ids['confettura']}"

    # Anna propone prima ancora di votare; «lo suono io» = candidatura.
    anna = _select_user(client, "Anna")
    bad = client.post(
        f"{base}/song-proposals", json={"title": "X", "link": "ftp://nope"}
    )
    assert bad.status_code == 422
    created = client.post(
        f"{base}/song-proposals",
        json={
            "title": "  Nuova  ",
            "link": "https://example.com/brano",
            "note": "In Re",
            "slots": [
                {"display_name": "Basso", "i_play": True},
                {"display_name": "Voce"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    song_id = created.json()["id"]
    ballot = client.get(f"{base}/ballot").json()
    assert ballot["has_voted"] is False
    proposal = next(song for song in ballot["songs"] if song["id"] == song_id)
    assert proposal["title"] == "Nuova"
    assert proposal["is_proposal"] and proposal["is_mine"]
    assert proposal["proposed_by"] == "Anna"
    assert [slot["selected"] for slot in proposal["slots"]] == [True, False]
    bass_id, voice_id = (slot["id"] for slot in proposal["slots"])

    # Bruno si candida alla Voce della proposta, ma non può modificarla.
    _select_user(client, "Bruno")
    assert (
        client.post(f"{base}/ballot", json={"slot_ids": [voice_id]}).status_code == 200
    )
    forbidden = client.put(
        f"/api/public/song-proposals/{song_id}", json={"title": "Mia"}
    )
    assert forbidden.status_code == 403

    # Anna toglie la Voce (sparisce anche la candidatura di Bruno) e aggiunge
    # la Batteria.
    client.post("/api/public/session", json={"user_id": anna})
    edited = client.put(
        f"/api/public/song-proposals/{song_id}",
        json={
            "title": "Nuova (live)",
            "slots": [
                {"id": bass_id, "display_name": "Basso elettrico", "i_play": True},
                {"display_name": "Batteria"},
            ],
        },
    )
    assert edited.status_code == 200, edited.text
    with test_session() as db:
        names = db.scalars(
            select(InstrumentSlot.display_name)
            .where(InstrumentSlot.song_id == song_id)
            .order_by(InstrumentSlot.position)
        ).all()
        assert names == ["Basso elettrico", "Batteria"]
        bruno = db.scalars(select(Musician).where(Musician.full_name == "Bruno")).one()
        assert (
            db.scalar(select(Application).where(Application.musician_id == bruno.id))
            is None
        )
        assert db.get(Song, song_id).link is None

    # Admin: la proposta non è nei brani né nell'algoritmo, ma nell'elenco.
    workspace = client.get(f"/api/confetture/{ids['confettura']}/workspace").json()
    assert song_id not in [song["id"] for song in workspace["songs"]]
    [pending] = workspace["proposals"]
    assert pending["title"] == "Nuova (live)"
    assert pending["proposed_by"] == "Anna"
    assert pending["created_at"].endswith(("Z", "+00:00"))
    assert pending["slots"][0]["candidates"] == ["Anna"]
    assert (
        client.post(f"/api/confetture/{ids['confettura']}/algorithm/run").status_code
        == 200
    )
    with test_session() as db:
        assert (
            db.scalar(
                select(Assignment).where(Assignment.instrument_slot_id == bass_id)
            )
            is None
        )
    kinds = [item["kind"] for item in client.get("/api/notifications").json()["items"]]
    assert "song_proposal" in kinds

    accepted = client.post(f"/api/songs/{song_id}/proposal/accept")
    assert accepted.status_code == 200
    songs = client.get(f"/api/confetture/{ids['confettura']}/workspace").json()["songs"]
    assert songs[-1]["id"] == song_id
    assert client.post(f"/api/songs/{song_id}/proposal/reject").status_code == 409
    late = client.put(f"/api/public/song-proposals/{song_id}", json={"title": "Tardi"})
    assert late.status_code == 409

    # Una seconda proposta rifiutata: sparisce dai brani, restano lo storico e
    # nessuna candidatura.
    other = client.post(
        f"{base}/song-proposals",
        json={"title": "Scartata", "slots": [{"display_name": "Sax", "i_play": True}]},
    ).json()["id"]
    rejected = client.post(
        f"/api/songs/{other}/proposal/reject",
        json={"reason": "  Ne abbiamo già una simile.  "},
    )
    assert rejected.status_code == 200
    with test_session() as db:
        assert (
            db.scalar(
                select(Application)
                .join(
                    InstrumentSlot, InstrumentSlot.id == Application.instrument_slot_id
                )
                .where(InstrumentSlot.song_id == other)
            )
            is None
        )
    client.post(f"{base}/ballot", json={})
    overview = client.get(f"{base}/overview").json()
    assert other not in [song["id"] for song in overview["songs"]]
    assert {(item["title"], item["status"]) for item in overview["proposals"]} == {
        ("Nuova (live)", "accepted"),
        ("Scartata", "rejected"),
    }
    # Il motivo lo vedono tutti, ma solo sulle proposte rifiutate.
    assert {
        item["title"]: item["rejection_reason"] for item in overview["proposals"]
    } == {"Nuova (live)": None, "Scartata": "Ne abbiamo già una simile."}
    assert other not in [
        song["id"] for song in client.get(f"{base}/ballot").json()["songs"]
    ]

    # Ritirare una proposta in attesa; a votazioni chiuse non si propone.
    third = client.post(f"{base}/song-proposals", json={"title": "Ritirata"}).json()[
        "id"
    ]
    assert client.delete(f"/api/public/song-proposals/{third}").status_code == 204
    with test_session() as db:
        assert db.get(Song, third) is None
        db.get(Confettura, ids["confettura"]).voting_open = False
        db.commit()
        assert db.scalars(
            select(Musician.full_name).order_by(Musician.full_name)
        ).all() == [
            "Anna",
            "Bruno",
        ]
    closed = client.post(f"{base}/song-proposals", json={"title": "Chiusa"})
    assert closed.status_code == 409


def test_reject_reason_is_optional_and_limited(auth_client: Client) -> None:
    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _admin_login(client, test_session)
    _select_user(client, "Anna")
    base = f"/api/public/confetture/{ids['confettura']}"
    client.post(f"{base}/ballot", json={})
    song_id = client.post(f"{base}/song-proposals", json={"title": "X"}).json()["id"]
    url = f"/api/songs/{song_id}/proposal/reject"
    assert client.post(url, json={"reason": "x" * 501}).status_code == 422
    assert client.post(url).status_code == 200
    [proposal] = client.get(f"{base}/overview").json()["proposals"]
    assert proposal["status"] == "rejected"
    assert proposal["rejection_reason"] is None


def test_admin_sees_comments_and_favorites_but_users_do_not(
    auth_client: Client,
) -> None:
    from app.models import InstrumentSlot

    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _admin_login(client, test_session)
    base = f"/api/public/confetture/{ids['confettura']}"
    with test_session() as db:
        song_id = db.get(InstrumentSlot, ids["Nascosto/Basso"]).song_id
        slot = db.scalars(
            select(InstrumentSlot).where(InstrumentSlot.song_id != song_id)
        ).first()
        song_id, slot_id = slot.song_id, slot.id
    _select_user(client, "Anna")
    sent = client.post(
        f"{base}/ballot",
        json={
            "slot_ids": [slot_id],
            "favorite_song_ids": [song_id],
            "notes": [{"song_id": song_id, "text": "Segreto del brano"}],
            "general_comment": "Segreto generale",
        },
    )
    assert sent.status_code == 200, sent.text

    workspace = client.get(f"/api/confetture/{ids['confettura']}/workspace").json()
    song = next(item for item in workspace["songs"] if item["id"] == song_id)
    assert [fan["musician_name"] for fan in song["fans"]] == ["Anna"]
    assert [(n["musician_name"], n["text"]) for n in song["voter_notes"]] == [
        ("Anna", "Segreto del brano")
    ]
    [anna] = workspace["musicians"]
    assert anna["general_comment"] == "Segreto generale"
    assert anna["favorite_songs"] == [song["title"]]
    assert anna["song_notes"] == [
        {
            "song_id": song_id,
            "song_title": song["title"],
            "text": "Segreto del brano",
        }
    ]

    # Un altro utente, e chi guarda solo la scaletta, non li vede.
    _select_user(client, "Bruno")
    client.post(f"{base}/ballot", json={})
    published = client.post(f"/api/confetture/{ids['confettura']}/snapshots")
    for path in (f"{base}/overview", f"{base}/ballot", "/api/public/current-setlist"):
        assert "Segreto" not in client.get(path).text
    assert "Segreto" not in published.text


def test_undo_never_deletes_votes_or_proposals(auth_client: Client) -> None:
    from app.models import Application, InstrumentSlot, Song

    client, test_session = auth_client
    ids = _current_with_songs(test_session)
    _admin_login(client, test_session)
    base = f"/api/public/confetture/{ids['confettura']}"
    undo = f"/api/confetture/{ids['confettura']}/undo"
    with test_session() as db:
        hidden = db.get(InstrumentSlot, ids["Nascosto/Basso"]).song_id
        slot = db.scalars(
            select(InstrumentSlot).where(InstrumentSlot.song_id != hidden)
        ).first()
        song_id, slot_id = slot.song_id, slot.id
        title = db.get(Song, song_id).title
    # Una proposta già presente quando l'admin lavora, poi ritirata.
    _select_user(client, "Anna")
    withdrawn = client.post(f"{base}/song-proposals", json={"title": "Via"}).json()
    client.patch(f"/api/songs/{song_id}", json={"tonality": "Re"})
    added = client.post(f"/api/songs/{song_id}/slots", json={"display_name": "Sax"})
    sax_id = added.json()["id"]

    # Dopo le modifiche dell'admin arrivano voti e una nuova proposta.
    client.delete(f"/api/public/song-proposals/{withdrawn['id']}")
    voted = client.post(f"{base}/ballot", json={"slot_ids": [slot_id, sax_id]})
    assert voted.status_code == 200, voted.text
    proposal = client.post(
        f"{base}/song-proposals",
        json={"title": "Nuova", "slots": [{"display_name": "Basso", "i_play": True}]},
    ).json()["id"]

    def votes() -> set[int]:
        with test_session() as db:
            return set(db.scalars(select(Application.instrument_slot_id)))

    before = votes()
    assert len(before) == 3
    first = client.post(undo)
    assert first.status_code == 200, first.text
    # Lo strumento già votato resta, e il messaggio lo dice.
    assert first.json()["description"] == (
        f"aggiunta di Sax in «{title}». Resta Sax: qualcuno si è già candidato"
    )
    second = client.post(undo)
    assert second.json()["description"] == f"modifica di «{title}» (tonalità)"
    assert votes() == before
    with test_session() as db:
        assert db.get(Song, song_id).tonality is None
        assert db.get(Song, proposal).title == "Nuova"


# --- Playlist e PDF nella Confettura attuale (richiesta 2026-12-29) ----------


def test_playlist_link_and_personal_pdf_of_current_confettura(
    auth_client: Client,
) -> None:
    from app.models import Musician

    client, test_session = auth_client
    _admin_login(client, test_session)
    created = client.post(
        "/api/confetture",
        json={
            "name": "Serata di prova",
            "event_date": "2026-05-01",
            "is_public_current": True,
            "playlist_url": "https://example.com/playlist",
        },
    )
    assert created.status_code == 201
    confettura_id = created.json()["id"]
    assert created.json()["playlist_url"] == "https://example.com/playlist"
    user_id = _select_user(client, "Zeta Rossi")

    [listed] = client.get("/api/public/confetture").json()
    assert listed["playlist_url"] == "https://example.com/playlist"
    assert listed["has_setlist"] is False
    url = f"/api/public/confetture/{confettura_id}/pdf"
    assert client.get(url).status_code == 404
    assert client.get(f"{url}?mine=true").status_code == 404

    with test_session() as db:
        musician = Musician(
            confettura_id=confettura_id,
            full_name="Zeta Rossi",
            declared_instruments_raw="",
            admin_notes="",
            site_user_id=user_id,
        )
        db.add(musician)
        db.flush()
        db.add(
            PublishedSnapshot(
                confettura_id=confettura_id,
                kind="provisional",
                schema_version=1,
                snapshot_json=SNAPSHOT_JSON.replace(
                    '"assignee_id": 7', f'"assignee_id": {musician.id}'
                ),
                published_at=datetime(2026, 4, 30, 20, 0, tzinfo=timezone.utc),
            )
        )
        db.commit()

    full = client.get(url)
    assert full.status_code == 200
    assert full.headers["content-type"] == "application/pdf"
    mine = client.get(f"{url}?mine=true")
    assert mine.status_code == 200
    assert mine.content.startswith(b"%PDF")
    assert "Zeta" in mine.headers["content-disposition"]

    # L'admin può togliere il link.
    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "correct horse battery"},
    )
    patched = client.patch(
        f"/api/confetture/{confettura_id}", json={"playlist_url": None}
    )
    assert patched.json()["playlist_url"] is None


def _add_confettura(
    client: Client, name: str, *, current: bool, published: bool
) -> int:
    with client[1]() as db:
        confettura = Confettura(
            name=name,
            event_date=date(2026, 5, 1),
            is_public_current=current,
            playlist_url="https://example.test/playlist",
        )
        db.add(confettura)
        db.flush()
        if published:
            db.add(
                PublishedSnapshot(
                    confettura_id=confettura.id,
                    kind="provisional",
                    schema_version=1,
                    snapshot_json=SNAPSHOT_JSON,
                    published_at=datetime(2026, 4, 1, tzinfo=timezone.utc),
                )
            )
        db.commit()
        return confettura.id


def test_current_setlist_is_readable_without_a_user(auth_client: Client) -> None:
    client, _ = auth_client
    archived_id = _add_confettura(auth_client, "Vecchia", current=False, published=True)
    empty = {"confettura_name": None, "playlist_url": None, "setlist": None}
    assert client.get("/api/public/current-setlist").json() == empty
    assert client.get("/api/public/current-setlist/pdf").status_code == 404

    current_id = _add_confettura(auth_client, "Attuale", current=True, published=True)
    data = client.get("/api/public/current-setlist").json()
    assert data["confettura_name"] == "Attuale"
    assert data["playlist_url"] == "https://example.test/playlist"
    assert data["setlist"]["confettura_id"] == current_id
    assert data["setlist"]["snapshot_kind"] == "provisional"
    pdf = client.get("/api/public/current-setlist/pdf", params={"style": "color"})
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")

    # Tutto il resto richiede ancora un utente.
    for path in (
        f"{archived_id}/setlist",
        f"{current_id}/setlist",
        f"{current_id}/pdf",
        f"{current_id}/ballot",
        f"{current_id}/overview",
    ):
        assert client.get(f"/api/public/confetture/{path}").status_code == 401


def test_current_setlist_not_published_yet(auth_client: Client) -> None:
    client, _ = auth_client
    _add_confettura(auth_client, "Attuale", current=True, published=False)
    data = client.get("/api/public/current-setlist").json()
    assert data["confettura_name"] == "Attuale"
    assert data["setlist"] is None
    assert client.get("/api/public/current-setlist/pdf").status_code == 404
