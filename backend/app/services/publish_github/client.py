"""Minimal GitHub Contents API client for public-site files."""

import base64
import re
from urllib.parse import quote

import httpx

GITHUB_API = "https://api.github.com"


class GitHubPublishError(RuntimeError):
    """A safe-to-display error returned by GitHub during site publication."""


def upload_file(
    client: httpx.Client,
    repo: str,
    token: str,
    path: str,
    content: bytes,
    message: str,
) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise GitHubPublishError(
            "GH_PAGES_REPO deve avere il formato proprietario/repository."
        )
    encoded_path = quote(path, safe="/")
    url = f"{GITHUB_API}/repos/{repo}/contents/{encoded_path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    current = client.get(url, headers=headers, params={"ref": "main"})
    sha: str | None = None
    if current.status_code == httpx.codes.OK:
        try:
            response_json = current.json()
        except ValueError as error:
            raise GitHubPublishError(
                "GitHub ha restituito una risposta non valida per il file."
            ) from error
        if not isinstance(response_json, dict) or not isinstance(
            response_json.get("sha"), str
        ):
            raise GitHubPublishError(
                f"GitHub non ha restituito lo SHA del file '{path}'."
            )
        sha = response_json["sha"]
    elif current.status_code != httpx.codes.NOT_FOUND:
        _raise_github_error(current.status_code)

    body: dict[str, str] = {
        "message": message,
        "content": base64.b64encode(content).decode("ascii"),
        "branch": "main",
    }
    if sha is not None:
        body["sha"] = sha
    updated = client.put(url, headers=headers, json=body)
    if updated.status_code not in (httpx.codes.OK, httpx.codes.CREATED):
        _raise_github_error(updated.status_code)


def _raise_github_error(status_code: int) -> None:
    if status_code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
        message = (
            "GitHub ha rifiutato la richiesta: controlla token, permessi Contents "
            "e limiti API."
        )
    elif status_code == httpx.codes.NOT_FOUND:
        message = "Repository GitHub non trovato o non accessibile al token."
    elif status_code == httpx.codes.CONFLICT:
        message = "Il repository è cambiato durante la pubblicazione. Riprova."
    elif status_code == httpx.codes.TOO_MANY_REQUESTS:
        message = "GitHub ha raggiunto il limite di richieste. Riprova più tardi."
    elif status_code >= 500:
        message = "GitHub non è al momento raggiungibile. Riprova più tardi."
    else:
        message = f"GitHub ha rifiutato la pubblicazione (HTTP {status_code})."
    raise GitHubPublishError(message)
