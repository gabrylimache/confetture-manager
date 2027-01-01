"""Manda le stesse richieste ai backend Python e PHP e confronta le risposte.

I due devono partire dagli stessi dati (`bin/console.php import-sqlite`), di
prova: lo script rinomina ed elimina utenti.
Uso: python php/local/compare_backends.py URL_PYTHON URL_PHP ADMIN PASSWORD
"""

import json
import sys
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener


class Client:
    def __init__(self, base: str) -> None:
        self.base = base
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def __call__(self, method: str, path: str, body: object = None) -> tuple:
        data = None if body is None else json.dumps(body).encode()
        request = Request(self.base + path, data, method=method)
        request.add_header("Content-Type", "application/json")
        try:
            response = self.opener.open(request, timeout=30)
        except HTTPError as error:
            response = error
        content = response.read()
        if content.startswith(b"%PDF-"):
            return response.status, response.headers["Content-Disposition"]
        data = json.loads(content) if content else None
        # Il PHP non riporta il contesto tecnico degli errori di validazione.
        if response.status == 422 and isinstance(data["detail"], list):
            for error in data["detail"]:
                error.pop("ctx", None)
        return response.status, data


def stable(value: object) -> object:
    """Toglie orari e numeri delle assegnazioni, diversi per forza tra i due."""
    if isinstance(value, dict):
        is_assignment = "is_locked" in value
        return {
            key: stable(item)
            for key, item in value.items()
            if key not in {"created_at", "voted_at"}
            and not (is_assignment and key == "id")
        }
    if isinstance(value, (list, tuple)):
        return [stable(item) for item in value]
    return value


def first_difference(left: object, right: object, path: str = "") -> str:
    if isinstance(left, dict) and isinstance(right, dict) and left.keys() == right.keys():
        pairs = [(key, left[key], right[key]) for key in left]
    elif isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        pairs = [(index, *pair) for index, pair in enumerate(zip(left, right))]
    else:
        return f"{path}: python {left!r:.300} | php {right!r:.300}"
    for key, a, b in pairs:
        if a != b:
            return first_difference(a, b, f"{path}/{key}")
    return f"stato atteso diverso: {left!r:.300}"


def main() -> None:
    python_url, php_url, admin, password = sys.argv[1:]
    clients = [Client(python_url), Client(php_url)]
    failures = checks = 0

    def same(expected: int, method: str, path: str, body: object = None):
        nonlocal failures, checks
        checks += 1
        left, right = (client(method, path, body) for client in clients)
        if stable(left) != stable(right) or left[0] != expected:
            failures += 1
            difference = first_difference(stable(left), stable(right))
            print(f"DIVERSO {method} {path} {body}\n  {difference}")
        return left[1]

    public, admin_api = "/api/public", "/api/site-users"
    # Senza utente: solo la scaletta attuale.
    current = same(200, "GET", f"{public}/current-setlist")
    setlist = current["setlist"]
    confettura = setlist["confettura_id"]
    for style in ("", "?style=bw", "?style=color"):
        same(200, "GET", f"{public}/current-setlist/pdf{style}")
    musician = setlist["musicians"][0]["id"]
    same(200, "GET", f"{public}/current-setlist/pdf?musician_id={musician}&style=color")
    same(404, "GET", f"{public}/current-setlist/pdf?musician_id=999999")
    same(422, "GET", f"{public}/current-setlist/pdf?style=verde")
    for path in ("setlist", "pdf", "ballot", "overview"):
        same(401, "GET", f"{public}/confetture/{confettura}/{path}")
    same(401, "POST", f"{public}/confetture/{confettura}/ballot", {})
    same(401, "GET", f"{public}/confetture")
    same(401, "GET", admin_api)
    same(401, "PATCH", f"{admin_api}/1", {"username": "x"})
    same(401, "DELETE", f"{admin_api}/1")

    # Un utente sceglie il suo nome, poi l'admin lo rinomina e lo elimina.
    users = same(200, "GET", f"{public}/users")
    first, second = users[0], users[1]
    same(200, "POST", f"{public}/session", {"user_id": first["id"]})
    same(200, "GET", f"{public}/session")
    for path in ("setlist", "pdf?style=color", "overview"):
        same(200, "GET", f"{public}/confetture/{confettura}/{path}")
    same(401, "DELETE", f"{admin_api}/{first['id']}")
    same(200, "POST", "/api/auth/login", {"username": admin, "password": password})
    same(200, "GET", admin_api)
    same(200, "GET", f"/api/confetture/{confettura}/pdf?style=color")
    same(200, "PATCH", f"{admin_api}/{first['id']}", {"username": "  Zoë D’Arco "})
    same(200, "PATCH", f"{admin_api}/{first['id']}", {"username": "Zoë D’Arco"})
    same(409, "PATCH", f"{admin_api}/{first['id']}", {"username": second["username"]})
    same(422, "PATCH", f"{admin_api}/{first['id']}", {"username": "   "})
    same(404, "PATCH", f"{admin_api}/999999", {"username": "Nessuno"})
    same(200, "GET", f"/api/confetture/{confettura}/workspace")
    same(200, "GET", f"{public}/current-setlist")
    same(200, "GET", admin_api)
    same(204, "DELETE", f"{admin_api}/{first['id']}")
    same(404, "DELETE", f"{admin_api}/{first['id']}")
    same(200, "GET", admin_api)
    same(200, "GET", f"/api/confetture/{confettura}/workspace")
    same(200, "GET", f"{public}/users")

    # Voto con «Ci tengo» e note, modifiche dell'admin, Annulla, rifiuto.
    base, ws = f"{public}/confetture/{confettura}", f"/api/confetture/{confettura}"
    same(200, "POST", f"{public}/session", {"user_id": second["id"]})
    songs = [s for s in same(200, "GET", f"{ws}/workspace")["songs"] if s["slots"]]
    song, other = songs[0], songs[1]
    slot = song["slots"][0]
    same(200, "PATCH", f"/api/songs/{song['id']}", {"tonality": "Re", "title": "Uno"})
    same(200, "PATCH", f"/api/songs/{other['id']}", {"is_hidden": True})
    same(200, "PATCH", f"/api/slots/{slot['id']}", {"admin_notes": "prova"})
    order = [item["id"] for item in same(200, "GET", f"{ws}/workspace")["songs"]]
    same(200, "PATCH", f"{ws}/songs/order", {"ordered_song_ids": order[::-1]})
    same(201, "POST", f"/api/songs/{song['id']}/slots", {"display_name": "Sax"})
    vote = {
        "slot_ids": [slot["id"]],
        "favorite_song_ids": [song["id"]],
        "notes": [{"song_id": song["id"], "text": "Nota “di prova” è"}],
        "general_comment": "Commento\nsu due righe",
    }
    same(200, "POST", f"{base}/ballot", vote)
    for title, reason in (("Prima", {"reason": " Troppo lunga "}), ("Seconda", None)):
        proposal = {"title": title, "slots": [{"display_name": "Basso", "i_play": True}]}
        song_id = same(201, "POST", f"{base}/song-proposals", proposal)["id"]
        same(200, "GET", f"{ws}/workspace")
        reject = f"/api/songs/{song_id}/proposal/reject"
        same(422, "POST", reject, {"reason": "x" * 501})
        same(200, "POST", reject, reason)
    same(200, "GET", f"{base}/overview")
    same(200, "POST", f"{ws}/algorithm/run")
    while same(200, "GET", f"{ws}/workspace") and last_undo(clients, ws):
        pass
    same(200, "GET", f"{base}/overview")

    print(f"{checks - failures}/{checks} risposte uguali")
    sys.exit(1 if failures else 0)


def last_undo(clients: list, ws: str) -> bool:
    """Un passo di Annulla su entrambi; falso quando la storia è finita."""
    left, right = (client("POST", f"{ws}/undo") for client in clients)
    if left != right:
        sys.exit(f"DIVERSO undo\n  python {left}\n  php    {right}")
    if left[0] == 200:
        print("  annullato:", left[1]["description"])
    return left[0] == 200


if __name__ == "__main__":
    main()
