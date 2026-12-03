"""Changed files and patches between two commits, from the GitHub API."""

from __future__ import annotations

from typing import Any

import httpx

from ai_services.change_impact.models import FileChange

GITHUB_API_URL = "https://api.github.com"
FILES_PER_PAGE = 100
MAX_FILE_PAGES = 30  # GitHub returns at most 3000 files for a comparison


class GitHubDiffError(RuntimeError):
    pass


class GitHubDiffService:
    def __init__(self, client: httpx.Client | None = None):
        self._client = client

    @staticmethod
    def _headers(token: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "RegForge",
        }

    def _get(self, url: str, token: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        client = self._client or httpx
        try:
            response = client.get(url, headers=self._headers(token), params=params, timeout=30.0,
                                  follow_redirects=True)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 404:
                raise GitHubDiffError("GitHub could not find that commit in the repository.") from exc
            if status in (401, 403):
                raise GitHubDiffError("GitHub refused access to the repository.") from exc
            if status == 422:
                raise GitHubDiffError("GitHub cannot compare these two commits.") from exc
            raise GitHubDiffError(f"GitHub request failed with HTTP {status}.") from exc
        except httpx.HTTPError as exc:
            raise GitHubDiffError(f"GitHub request failed: {type(exc).__name__}.") from exc
        return response.json()

    def get_commit_parents(self, owner: str, repository: str, sha: str, token: str) -> list[str]:
        data = self._get(f"{GITHUB_API_URL}/repos/{owner}/{repository}/commits/{sha}", token,
                         params={"per_page": 1})
        return [parent["sha"] for parent in data.get("parents", [])]

    def compare(self, owner: str, repository: str, base: str, head: str, token: str) -> dict[str, Any]:
        """Files changed from ``base`` to ``head`` (three-dot comparison).

        Returns ``{"files": [FileChange], "merge_base_sha", "ahead_by",
        "truncated"}``.
        """
        url = f"{GITHUB_API_URL}/repos/{owner}/{repository}/compare/{base}...{head}"
        files: list[FileChange] = []
        merge_base_sha, ahead_by, truncated = None, 0, False
        for page in range(1, MAX_FILE_PAGES + 1):
            data = self._get(url, token, params={"per_page": FILES_PER_PAGE, "page": page})
            if page == 1:
                merge_base_sha = (data.get("merge_base_commit") or {}).get("sha")
                ahead_by = data.get("ahead_by", 0)
            batch = data.get("files") or []
            files.extend(self._file_change(item) for item in batch)
            if len(batch) < FILES_PER_PAGE:
                break
        else:
            truncated = True
        return {"files": files, "merge_base_sha": merge_base_sha, "ahead_by": ahead_by, "truncated": truncated}

    @staticmethod
    def _file_change(item: dict[str, Any]) -> FileChange:
        status = item.get("status", "modified")
        return FileChange(
            path=item["filename"],
            status=status,
            previous_path=item.get("previous_filename"),
            additions=item.get("additions", 0),
            deletions=item.get("deletions", 0),
            patch=item.get("patch"),
        )
