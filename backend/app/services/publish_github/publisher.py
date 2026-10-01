"""Upload generated static-site files using GitHub's Contents API."""

from collections.abc import Sequence
import re

import httpx

from app.config import Settings
from app.services.publish_github.client import GitHubPublishError, upload_file
from app.services.publish_github.payloads import PublicationFile


def validate_github_settings(settings: Settings) -> tuple[str, str]:
    repo = settings.gh_pages_repo.strip()
    token = settings.gh_pages_token.strip()
    if not repo or not token:
        raise GitHubPublishError(
            "Configura GH_PAGES_REPO e GH_PAGES_TOKEN nel file .env locale."
        )
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise GitHubPublishError(
            "GH_PAGES_REPO deve avere il formato proprietario/repository."
        )
    return repo, token


def publish_files(
    settings: Settings,
    files: Sequence[PublicationFile],
    transport: httpx.BaseTransport | None = None,
) -> None:
    repo, token = validate_github_settings(settings)

    try:
        with httpx.Client(timeout=20.0, transport=transport) as client:
            for file in files:
                upload_file(
                    client,
                    repo,
                    token,
                    file.path,
                    file.content,
                    "Pubblica aggiornamento Confetture",
                )
    except httpx.TimeoutException as error:
        raise GitHubPublishError(
            "Timeout durante la pubblicazione su GitHub. Riprova."
        ) from error
    except httpx.RequestError as error:
        raise GitHubPublishError(
            "GitHub non è raggiungibile. Verifica la connessione e riprova."
        ) from error
