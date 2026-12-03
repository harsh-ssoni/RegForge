"""Repository snapshots built from GitHub's tree and blob APIs.

The tarball endpoint always sends every file, so one commit that carries
large data files (model weights, vector indexes) costs minutes on a slow
link even when only a few small source files matter. Here:

* one request lists the commit's files with their sizes;
* files above ``max_blob_bytes`` are skipped (the change-impact engine
  cannot parse them and the test sandbox leaves them out anyway);
* the rest are fetched in parallel and cached on disk by blob SHA, so a
  file shared by the parent and the commit, or by repeated analyses, is
  downloaded once.

Very large repositories (truncated tree, or more than ``max_files`` files)
fall back to the tarball download.
"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

import httpx

from app.services.github_repository_snapshot_service import GitHubRepositorySnapshotService

logger = logging.getLogger(__name__)

GITHUB_API_URL = "https://api.github.com"


class GitHubTreeSnapshotService:
    def __init__(
        self,
        *,
        cache_dir: str | os.PathLike | None = None,
        max_blob_bytes: int = 2 * 1024 * 1024,
        max_files: int = 3000,
        max_cache_bytes: int = 768 * 1024 * 1024,
        workers: int = 12,
        client: httpx.Client | None = None,
        fallback: GitHubRepositorySnapshotService | None = None,
    ):
        self.cache_dir = Path(cache_dir or os.getenv("SNAPSHOT_BLOB_CACHE_DIR", "/tmp/regforge-blob-cache"))
        self.max_blob_bytes = max_blob_bytes
        self.max_files = max_files
        self.max_cache_bytes = max_cache_bytes
        self.workers = workers
        self._client = client
        self.fallback = fallback or GitHubRepositorySnapshotService()
        # Paths of files left out of the most recent snapshot (too large).
        self.skipped: list[str] = []
        self._lock = threading.Lock()

    # ----------------------------------------------------------- public API
    def download_snapshot(self, owner: str, repository: str, commit_sha: str, access_token: str) -> Path:
        """Materialise the commit; returns the repository root.
        ``cleanup_snapshot(root.parent.parent)`` removes it (same contract
        as the tarball service)."""
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "RegForge",
        }
        client = self._client or httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0))
        try:
            response = client.get(
                f"{GITHUB_API_URL}/repos/{owner}/{repository}/git/trees/{commit_sha}",
                params={"recursive": "1"}, headers=headers,
            )
            if response.status_code == 404:
                raise RuntimeError("GitHub repository or commit was not found.")
            response.raise_for_status()
            tree = response.json()
            blobs = [
                e for e in tree.get("tree", [])
                if e.get("type") == "blob" and e.get("mode") != "120000"  # skip symlinks
            ]
            if tree.get("truncated") or len(blobs) > self.max_files:
                logger.info("Tree of %s/%s@%s is too large; using the tarball.", owner, repository, commit_sha[:7])
                self.skipped = []
                return self.fallback.download_snapshot(owner, repository, commit_sha, access_token)

            wanted = [e for e in blobs if int(e.get("size") or 0) <= self.max_blob_bytes]
            self.skipped = sorted(e["path"] for e in blobs if int(e.get("size") or 0) > self.max_blob_bytes)

            snapshot_dir = Path(tempfile.mkdtemp(prefix="reqforge_snapshot_"))
            root = snapshot_dir / "repository" / f"{repository}-{commit_sha[:7]}"
            root.mkdir(parents=True)
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                raw_headers = {**headers, "Accept": "application/vnd.github.raw"}

                def fetch(entry: dict) -> None:
                    target = root.joinpath(*PurePosixPath(entry["path"]).parts)
                    if not target.resolve().is_relative_to(root.resolve()):
                        return  # never write outside the snapshot
                    data = self._blob(client, owner, repository, entry["sha"], raw_headers)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)

                with ThreadPoolExecutor(max_workers=self.workers) as pool:
                    for future in [pool.submit(fetch, entry) for entry in wanted]:
                        future.result()
            except Exception:
                self.cleanup_snapshot(snapshot_dir)
                raise
            self._evict()
            return root
        except httpx.HTTPError as exc:
            raise RuntimeError(f"GitHub snapshot request failed: {exc}") from exc
        finally:
            if self._client is None:
                client.close()

    @staticmethod
    def cleanup_snapshot(snapshot_directory: Path) -> None:
        GitHubRepositorySnapshotService.cleanup_snapshot(snapshot_directory)

    # ------------------------------------------------------------- internals
    def _blob(self, client: httpx.Client, owner: str, repository: str, sha: str, headers: dict) -> bytes:
        cached = self.cache_dir / sha[:2] / sha
        if cached.is_file():
            try:
                os.utime(cached)  # mark as recently used
                return cached.read_bytes()
            except OSError:
                pass
        for attempt in range(3):
            response = client.get(f"{GITHUB_API_URL}/repos/{owner}/{repository}/git/blobs/{sha}", headers=headers)
            if response.status_code < 500 or attempt == 2:
                break
        response.raise_for_status()
        data = response.content
        try:
            cached.parent.mkdir(parents=True, exist_ok=True)
            partial = cached.with_suffix(f".{threading.get_ident()}.part")
            partial.write_bytes(data)
            partial.replace(cached)  # atomic: concurrent readers never see half a file
        except OSError:
            logger.debug("Could not cache blob %s", sha, exc_info=True)
        return data

    def _evict(self) -> None:
        """Keep the blob cache under its size limit, dropping least recently used."""
        with self._lock:
            try:
                files = [p for p in self.cache_dir.rglob("*") if p.is_file()]
                stats = [(p, p.stat()) for p in files]
            except OSError:
                return
            total = sum(s.st_size for _, s in stats)
            if total <= self.max_cache_bytes:
                return
            for path, stat in sorted(stats, key=lambda item: item[1].st_mtime):
                if total <= self.max_cache_bytes * 0.8:
                    break
                try:
                    path.unlink()
                    total -= stat.st_size
                except OSError:
                    pass

