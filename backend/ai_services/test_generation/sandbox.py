"""A minimal client for the Podman API (Docker-compatible endpoints).

Every test run gets a fresh container. Files go in and out through the
archive endpoints rather than bind mounts, because a bind-mount path is
resolved inside the Podman machine, not inside the worker container that
calls the API.

Isolation of a test container: no network, every capability dropped,
no-new-privileges, an unprivileged user, memory/CPU/process limits and a
wall-clock timeout after which it is killed. The container is always
removed afterwards.
"""

from __future__ import annotations

import io
import logging
import struct
import tarfile
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO

import httpx

logger = logging.getLogger(__name__)

API = "/v1.41"
NOBODY = 65534
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache",
    ".pytest_cache", ".next", ".nuxt", ".gradle", ".idea", ".dart_tool", "target",
}
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 250 * 1024 * 1024


class SandboxUnavailable(RuntimeError):
    """The Podman API cannot be reached from this worker."""


@dataclass
class ContainerRun:
    exit_code: int | None
    timed_out: bool
    logs: str
    outputs: dict[str, bytes]  # file name -> content, from the output directory
    container_id: str | None = None


def _demux(raw: bytes) -> str:
    """Docker log stream: 8-byte frame headers unless the container has a TTY."""
    if len(raw) < 8 or raw[0] not in (0, 1, 2) or raw[1:4] != b"\x00\x00\x00":
        return raw.decode("utf-8", errors="replace")
    out, offset = [], 0
    while offset + 8 <= len(raw):
        size = struct.unpack(">I", raw[offset + 4: offset + 8])[0]
        out.append(raw[offset + 8: offset + 8 + size])
        offset += 8 + size
    return b"".join(out).decode("utf-8", errors="replace")


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes, mode: int = 0o644, owner: int = NOBODY) -> None:
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime = len(data), mode, int(time.time())
    info.uid = info.gid = owner
    tar.addfile(info, io.BytesIO(data))


def _add_dir(tar: tarfile.TarFile, name: str, mode: int = 0o755, owner: int = NOBODY) -> None:
    info = tarfile.TarInfo(name)
    info.type, info.mode, info.mtime = tarfile.DIRTYPE, mode, int(time.time())
    info.uid = info.gid = owner
    tar.addfile(info)


def build_archive(
    *,
    repo_root: Path | None,
    files: dict[str, str | bytes],
    repo_prefix: str = "work/repo",
    owner: int = NOBODY,
) -> tuple[IO[bytes], list[str]]:
    """A tar (spooled to disk) holding the repository snapshot under
    ``repo_prefix`` plus ``files`` (absolute in-container paths without the
    leading slash). Returns (file object, warnings)."""
    spool = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)
    warnings: list[str] = []
    with tarfile.open(fileobj=spool, mode="w") as tar:
        _add_dir(tar, "out", 0o777, owner)
        _add_dir(tar, "work", 0o755, owner)
        if repo_root is not None:
            total = 0
            _add_dir(tar, repo_prefix, 0o755, owner)
            stack = [repo_root]
            while stack:
                directory = stack.pop()
                try:
                    entries = sorted(directory.iterdir())
                except OSError:
                    continue
                for entry in entries:
                    if entry.is_symlink():
                        continue
                    relative = entry.relative_to(repo_root).as_posix()
                    if entry.is_dir():
                        if entry.name in SKIP_DIRS:
                            continue
                        _add_dir(tar, f"{repo_prefix}/{relative}", 0o755, owner)
                        stack.append(entry)
                        continue
                    try:
                        size = entry.stat().st_size
                    except OSError:
                        continue
                    if size > MAX_FILE_BYTES:
                        continue
                    if total + size > MAX_TOTAL_BYTES:
                        if not warnings:
                            warnings.append("The repository is large; some files were left out of the sandbox.")
                        continue
                    total += size
                    _add_bytes(tar, f"{repo_prefix}/{relative}", entry.read_bytes(), 0o644, owner)
        made_dirs: set[str] = set()
        for name, content in files.items():
            parts = name.split("/")[:-1]
            for depth in range(1, len(parts) + 1):
                directory = "/".join(parts[:depth])
                if directory not in made_dirs and directory not in {"out", "work", repo_prefix}:
                    made_dirs.add(directory)
                    _add_dir(tar, directory, 0o755, owner)
            data = content.encode("utf-8") if isinstance(content, str) else content
            _add_bytes(tar, name, data, 0o755 if name.endswith(".sh") else 0o644, owner)
    spool.seek(0)
    return spool, warnings


class PodmanClient:
    def __init__(self, socket_path: str, *, transport: httpx.BaseTransport | None = None):
        self.socket_path = socket_path
        self._client = httpx.Client(
            transport=transport or httpx.HTTPTransport(uds=socket_path),
            base_url="http://podman" + API,
            timeout=httpx.Timeout(60.0, connect=5.0),
        )

    def close(self) -> None:
        self._client.close()

    # -------------------------------------------------------------- basics
    def ping(self) -> None:
        try:
            response = self._client.get("/_ping", timeout=5.0)
            response.raise_for_status()
        except (httpx.HTTPError, OSError) as exc:
            raise SandboxUnavailable(
                f"The test sandbox (Podman API at {self.socket_path}) is not reachable: {type(exc).__name__}."
            ) from exc

    def image_exists(self, reference: str) -> bool:
        return self._client.get(f"/images/{reference}/json").status_code == 200

    def pull(self, reference: str, timeout: float = 900.0) -> None:
        image, _, tag = reference.rpartition(":")
        if "/" in tag or not image:
            image, tag = reference, "latest"
        with self._client.stream(
            "POST", "/images/create", params={"fromImage": image, "tag": tag}, timeout=timeout
        ) as response:
            response.raise_for_status()
            last = ""
            for line in response.iter_lines():
                last = line or last
        if "error" in last.lower():
            raise RuntimeError(f"Pulling {reference} failed: {last[:300]}")

    def ensure_image(self, reference: str) -> None:
        if not self.image_exists(reference):
            logger.info("Pulling sandbox image %s", reference)
            self.pull(reference)

    def commit(self, container_id: str, repository: str, tag: str) -> None:
        response = self._client.post(
            "/commit", params={"container": container_id, "repo": repository, "tag": tag}, timeout=600.0
        )
        response.raise_for_status()

    # ----------------------------------------------------------- containers
    def run(
        self,
        *,
        image: str,
        command: list[str],
        archive: IO[bytes],
        timeout: float,
        network: bool = False,
        user: str = f"{NOBODY}:{NOBODY}",
        env: dict[str, str] | None = None,
        memory_mb: int = 1536,
        output_dir: str = "/out",
        keep: bool = False,
        labels: dict[str, str] | None = None,
    ) -> ContainerRun:
        """Create, fill, start and wait for a container. Removes it unless
        ``keep`` (then the caller must call ``remove``)."""
        host_config = {
            "NetworkMode": "bridge" if network else "none",
            "Memory": memory_mb * 1024 * 1024,
            "MemorySwap": memory_mb * 1024 * 1024,
            "NanoCpus": 2_000_000_000,
            "PidsLimit": 512,
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges"],
            "Tmpfs": {"/tmp": "rw,exec,size=512m,mode=1777"},
        }
        if network:
            # Installing packages runs as root (pip, npm): keep default capabilities.
            host_config["CapDrop"] = []
        body = {
            "Image": image,
            "Cmd": command,
            "User": user,
            "WorkingDir": "/work",
            "Env": [f"{k}={v}" for k, v in (env or {}).items()],
            "Labels": {"io.regforge.sandbox": "true", **(labels or {})},
            "NetworkDisabled": not network,
            "HostConfig": host_config,
        }
        response = self._client.post("/containers/create", json=body)
        if response.status_code >= 400:
            raise RuntimeError(f"Creating a sandbox container failed: {response.text[:300]}")
        container_id = response.json()["Id"]
        timed_out = False
        try:
            upload = self._client.put(
                f"/containers/{container_id}/archive",
                params={"path": "/"},
                content=archive.read(),
                headers={"Content-Type": "application/x-tar"},
                timeout=300.0,
            )
            if upload.status_code >= 400:
                raise RuntimeError(f"Copying files into the sandbox failed: {upload.text[:300]}")
            self._client.post(f"/containers/{container_id}/start").raise_for_status()
            exit_code: int | None = None
            try:
                waited = self._client.post(
                    f"/containers/{container_id}/wait",
                    timeout=httpx.Timeout(timeout + 10, connect=5.0),
                )
                exit_code = waited.json().get("StatusCode")
            except httpx.ReadTimeout:
                timed_out = True
                self._client.post(f"/containers/{container_id}/kill")
                self._client.post(f"/containers/{container_id}/wait", timeout=30.0)
            logs = _demux(
                self._client.get(
                    f"/containers/{container_id}/logs", params={"stdout": "true", "stderr": "true"}
                ).content
            )
            outputs = self._read_dir(container_id, output_dir)
            return ContainerRun(exit_code, timed_out, logs, outputs, container_id if keep else None)
        finally:
            if not keep:
                self.remove(container_id)

    def remove(self, container_id: str) -> None:
        try:
            self._client.delete(f"/containers/{container_id}", params={"force": "true", "v": "true"})
        except httpx.HTTPError:
            logger.warning("Could not remove sandbox container %s", container_id)

    def _read_dir(self, container_id: str, path: str) -> dict[str, bytes]:
        response = self._client.get(f"/containers/{container_id}/archive", params={"path": path}, timeout=120.0)
        if response.status_code != 200:
            return {}
        files: dict[str, bytes] = {}
        with tarfile.open(fileobj=io.BytesIO(response.content), mode="r:*") as tar:
            for member in tar.getmembers():
                if member.isfile() and member.size <= 4 * 1024 * 1024:
                    handle = tar.extractfile(member)
                    if handle is not None:
                        files[member.name.split("/")[-1]] = handle.read()
        return files

