"""Keep a repository's owner/name in sync with GitHub.

GitHub repositories have a permanent numeric id, but owner/name change when
a user or organisation is renamed or the repo is renamed/transferred. GitHub
redirects the old name: reads (301/302) still work, but writes get a 307 that
API clients don't follow, so committing documentation failed after the
owner's username changed (Harsh-s7-hub -> harsh-ssoni).

`refresh_full_name` asks GitHub for the current name by id and stores it.
"""

from __future__ import annotations

import logging

import httpx
from sqlalchemy.orm import Session

from app.models.github_repositories import GitHubRepository

logger = logging.getLogger(__name__)

GITHUB_API_URL = "https://api.github.com"


def refresh_full_name(db: Session, repository: GitHubRepository, access_token: str) -> str:
    """Return the repository's current "owner/name", updating the DB if it
    changed. Falls back to the stored name if GitHub can't be reached."""
    try:
        response = httpx.get(
            f"{GITHUB_API_URL}/repositories/{repository.github_repo_id}",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=15.0,
        )
        response.raise_for_status()
        data = response.json()
    except Exception:
        logger.warning("Could not refresh name of repository %s; using stored name.", repository.github_repo_id)
        return repository.full_name

    current = data.get("full_name")
    if current and current != repository.full_name:
        logger.info("Repository %s renamed: %s -> %s", repository.github_repo_id, repository.full_name, current)
        repository.full_name = current
        repository.name = data.get("name") or repository.name
        repository.owner_login = (data.get("owner") or {}).get("login") or repository.owner_login
        repository.html_url = data.get("html_url") or repository.html_url
        db.commit()
    return repository.full_name
