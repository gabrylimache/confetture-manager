"""Minimal GitHub Git Data API client for atomic public-site publication."""

import base64

import httpx

GITHUB_API = "https://api.github.com"


class GitHubPublishError(RuntimeError):
    """A safe-to-display error returned by GitHub during site publication."""


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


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
    elif status_code == httpx.codes.UNPROCESSABLE_ENTITY:
        message = "GitHub ha rifiutato i dati inviati (richiesta non valida)."
    elif status_code == httpx.codes.TOO_MANY_REQUESTS:
        message = "GitHub ha raggiunto il limite di richieste. Riprova più tardi."
    elif status_code >= 500:
        message = "GitHub non è al momento raggiungibile. Riprova più tardi."
    else:
        message = f"GitHub ha rifiutato la pubblicazione (HTTP {status_code})."
    raise GitHubPublishError(message)


def _request_json(
    client: httpx.Client,
    method: str,
    url: str,
    headers: dict[str, str],
    **kwargs: object,
) -> dict[str, object]:
    response = client.request(method, url, headers=headers, **kwargs)
    if response.status_code >= 400:
        _raise_github_error(response.status_code)
    try:
        data = response.json()
    except ValueError as error:
        raise GitHubPublishError(
            "GitHub ha restituito una risposta non valida."
        ) from error
    if not isinstance(data, dict):
        raise GitHubPublishError("GitHub ha restituito una risposta inattesa.")
    return data


def get_branch_head_sha(
    client: httpx.Client, repo: str, token: str, branch: str
) -> str:
    """SHA dell'ultimo commit del branch (per ancorare il nuovo commit)."""
    url = f"{GITHUB_API}/repos/{repo}/git/ref/heads/{branch}"
    data = _request_json(client, "GET", url, _headers(token))
    sha = data.get("object", {}).get("sha") if isinstance(data.get("object"), dict) else None
    if not isinstance(sha, str):
        raise GitHubPublishError("GitHub non ha restituito lo SHA del branch.")
    return sha


def get_commit_tree_sha(
    client: httpx.Client, repo: str, token: str, commit_sha: str
) -> str:
    """SHA dell'albero associato a un commit (base su cui costruire il nuovo)."""
    url = f"{GITHUB_API}/repos/{repo}/git/commits/{commit_sha}"
    data = _request_json(client, "GET", url, _headers(token))
    tree = data.get("tree")
    sha = tree.get("sha") if isinstance(tree, dict) else None
    if not isinstance(sha, str):
        raise GitHubPublishError("GitHub non ha restituito l'albero del commit.")
    return sha


def create_blob(client: httpx.Client, repo: str, token: str, content: bytes) -> str:
    """Carica il contenuto di un file come blob, senza ancora collegarlo a nulla."""
    url = f"{GITHUB_API}/repos/{repo}/git/blobs"
    body = {"content": base64.b64encode(content).decode("ascii"), "encoding": "base64"}
    data = _request_json(client, "POST", url, _headers(token), json=body)
    sha = data.get("sha")
    if not isinstance(sha, str):
        raise GitHubPublishError("GitHub non ha restituito lo SHA del blob.")
    return sha


def create_tree(
    client: httpx.Client,
    repo: str,
    token: str,
    base_tree_sha: str,
    entries: list[dict[str, str]],
) -> str:
    """Nuovo albero = albero attuale + i blob aggiornati/aggiunti (via base_tree)."""
    url = f"{GITHUB_API}/repos/{repo}/git/trees"
    body = {"base_tree": base_tree_sha, "tree": entries}
    data = _request_json(client, "POST", url, _headers(token), json=body)
    sha = data.get("sha")
    if not isinstance(sha, str):
        raise GitHubPublishError("GitHub non ha restituito lo SHA dell'albero.")
    return sha


def create_commit(
    client: httpx.Client,
    repo: str,
    token: str,
    message: str,
    tree_sha: str,
    parent_sha: str,
) -> str:
    """Un solo commit, con l'ultimo commit del branch come unico genitore."""
    url = f"{GITHUB_API}/repos/{repo}/git/commits"
    body = {"message": message, "tree": tree_sha, "parents": [parent_sha]}
    data = _request_json(client, "POST", url, _headers(token), json=body)
    sha = data.get("sha")
    if not isinstance(sha, str):
        raise GitHubPublishError("GitHub non ha restituito lo SHA del commit.")
    return sha


def update_branch_head(
    client: httpx.Client,
    repo: str,
    token: str,
    branch: str,
    commit_sha: str,
) -> None:
    """Ultimo passo: sposta main sul nuovo commit. Se fallisce, main resta invariato."""
    url = f"{GITHUB_API}/repos/{repo}/git/refs/heads/{branch}"
    response = client.patch(
        url,
        headers=_headers(token),
        json={"sha": commit_sha, "force": False},
    )
    if response.status_code >= 400:
        _raise_github_error(response.status_code)