"""Upload generated static-site files as a single atomic Git commit."""

from collections.abc import Sequence
import re

import httpx

from app.config import Settings
from app.services.publish_github.client import (
    GitHubPublishError,
    create_blob,
    create_commit,
    create_tree,
    get_branch_head_sha,
    get_commit_tree_sha,
    update_branch_head,
)
from app.services.publish_github.payloads import PublicationFile

BRANCH = "main"
COMMIT_MESSAGE = "Pubblica aggiornamento Confetture"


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
    if not files:
        return

    try:
        with httpx.Client(timeout=20.0, transport=transport) as client:
            head_sha = get_branch_head_sha(client, repo, token, BRANCH)
            base_tree_sha = get_commit_tree_sha(client, repo, token, head_sha)

            tree_entries = [
                {
                    "path": file.path,
                    "mode": "100644",
                    "type": "blob",
                    "sha": create_blob(client, repo, token, file.content),
                }
                for file in files
            ]

            new_tree_sha = create_tree(client, repo, token, base_tree_sha, tree_entries)
            new_commit_sha = create_commit(
                client, repo, token, COMMIT_MESSAGE, new_tree_sha, head_sha
            )
            update_branch_head(client, repo, token, BRANCH, new_commit_sha)
    except httpx.TimeoutException as error:
        raise GitHubPublishError(
            "Timeout durante la pubblicazione su GitHub. Riprova."
        ) from error
    except httpx.RequestError as error:
        raise GitHubPublishError(
            "GitHub non è raggiungibile. Verifica la connessione e riprova."
        ) from error