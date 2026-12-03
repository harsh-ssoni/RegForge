# Running RegForge with Podman

RegForge runs as one Compose project (`compose.yaml` at the repository root) on
Podman. Docker is not required.

## Services

| Service | Image | Purpose | Host port |
|---|---|---|---|
| `redis` | `docker.io/library/redis:7.4-alpine` | Celery broker/result backend | 127.0.0.1:6379 |
| `qdrant` | `docker.io/qdrant/qdrant` | Semantic code vectors | 127.0.0.1:6333 |
| `neo4j` | `docker.io/library/neo4j:5-community` | Code knowledge graph | 127.0.0.1:7474 / 7687 |
| `ollama` | `docker.io/ollama/ollama` | Local LLM (`qwen2.5-coder:7b`) | 127.0.0.1:11434 |
| `ollama-init` | same | One-shot: pulls the model if missing | – |
| `migrate` | `localhost/regforge-backend` | One-shot: `alembic upgrade head` | – |
| `backend` | `localhost/regforge-backend` | FastAPI API | 8001 |
| `worker` | `localhost/regforge-backend` | Celery worker: documentation and change-impact analysis | 127.0.0.1:9808 (metrics) |
| `test-runner` | `localhost/regforge-backend` | Celery worker for the `tests` queue: runs generated tests in sandbox containers | – |
| `web` | `localhost/regforge-web` | Next.js dashboard | 3000 |
| `watchdock` | `ghcr.io/cobanov/watchdock` | Container watchdog + phone alerts | 127.0.0.1:9622 |

PostgreSQL is hosted on Supabase and is not containerised.

Inside the `regforge` network, services reach each other by name
(`redis:6379`, `qdrant:6333`, `neo4j:7687`, `ollama:11434`). `compose.yaml`
injects these into the backend and worker, overriding the host-oriented
values in `backend/.env`.

Data persists in named volumes (`regforge_redis_data`, `regforge_qdrant_data`,
`regforge_neo4j_data`, `regforge_ollama_models`, `regforge_hf_cache`,
`regforge_watchdock_data`). `podman compose down` keeps them. Only
`podman compose down -v` deletes them.

## Why the Podman-specific changes

- **Fully qualified image names** (`docker.io/...`, `ghcr.io/...`). Podman
  does not assume Docker Hub for short names; unqualified names prompt or fail.
- **`Containerfile`** instead of `Dockerfile`. This is Podman's native name; the
  syntax is identical.
- **Health checks live in `compose.yaml`**. Podman builds OCI images by
  default, and OCI images drop Dockerfile `HEALTHCHECK` instructions.
- **Rootful machine for WatchDock**. WatchDock reads the container engine
  socket. With a rootful machine that is `/run/podman/podman.sock`, which
  serves the Docker-compatible API WatchDock uses.
- **Non-root application user** (`uid 10001`) in the backend image.
- **CPU-only PyTorch** in the backend image. The default CUDA build adds
  several GB and the Podman machine has no GPU.

## One-time setup (Windows)

```powershell
winget install -e --id RedHat.Podman
podman machine init --rootful --memory 12288 --cpus 6
podman machine start
python -m pip install --user podman-compose
```

On a WSL-backed machine, `--memory` is governed by WSL; if Ollama is OOM-killed,
raise `memory=` in `%UserProfile%\.wslconfig` and run `wsl --shutdown`.

Configure secrets (never committed):

```powershell
copy .env.example .env                    # NEO4J_PASSWORD, ports, PUBLIC_API_URL
copy backend\.env.example backend\.env    # Supabase, GitHub App/OAuth, Firebase
# GitHub App key and Firebase service account go in backend\secrets\
```

## Start / stop

Use the wrapper. It checks the `.env` files, starts the Podman machine, and runs
every container with `--health-on-failure=restart`:

```powershell
.\scripts\regforge.ps1 up              # build + start everything
.\scripts\regforge.ps1 status          # containers + per-dependency readiness
.\scripts\regforge.ps1 logs backend worker
.\scripts\regforge.ps1 down
```

Why `--health-on-failure=restart`: Podman's Docker-compatible API does not
report health status to WatchDock (verified: an unhealthy container shows as
plain "Up"). With this flag Podman restarts an unhealthy container. That
self-heals it and produces stop/start events, which WatchDock does alert on.

Equivalent raw commands. Podman rejects `--health-on-failure` for containers
without a health check (watchdock, migrate, ollama-init), so start those
separately:

```powershell
python -m podman_compose build
python -m podman_compose --podman-run-args='--health-on-failure=restart' up -d --no-deps redis qdrant neo4j ollama
python -m podman_compose up -d --no-deps migrate ollama-init watchdock
podman wait regforge-migrate
python -m podman_compose --podman-run-args='--health-on-failure=restart' up -d --no-deps backend worker web
podman compose ps                  # STATUS shows (healthy) once checks pass
podman compose logs -f backend worker
podman compose down                # stop; data volumes are kept
```

`podman compose` delegates to `podman-compose`. `python -m podman_compose ...`
works the same way.

Check the stack:

```powershell
curl http://localhost:8001/health/ready     # per-dependency status
curl http://localhost:8001/metrics          # Prometheus text metrics
start http://localhost:9622                 # WatchDock dashboard
```

## GPU: run Ollama natively on Windows (recommended)

Ollama inside the Podman VM is CPU-only. On this project's laptop (RTX 3050,
4 GB) native Windows Ollama measured: prompt reading 12-17 -> ~3400 tok/s,
writing 2.3 -> ~8 tok/s (the 7B model does not fully fit in 4 GB, so ~44% of
it runs on the GPU). A full document drops from ~10-15 min to a few minutes.

```powershell
winget install -e --id Ollama.Ollama
setx OLLAMA_HOST 0.0.0.0:11435          # different port than the container; reachable from Podman
setx OLLAMA_FLASH_ATTENTION 1           # faster prompt processing
setx OLLAMA_KV_CACHE_TYPE q8_0          # smaller cache, more layers on the GPU
setx OLLAMA_KEEP_ALIVE 10m
# quit Ollama from the tray and start it again, then:
$env:OLLAMA_HOST="127.0.0.1:11435"; ollama pull qwen2.5-coder:7b
```

In the root `.env`:

```dotenv
OLLAMA_ON_WINDOWS=true
OLLAMA_WINDOWS_PORT=11435
```

`scripts/regforge.ps1 up` then finds the Windows host address as seen from the
Podman VM (it can change after a reboot), points the backend and worker at it,
and skips the CPU-only `ollama` container. Check with `.\scriptsegforge.ps1 status`
(component `ollama` should be `up`). Ollama must be running on Windows (it
starts at login from the tray).

## Test generation sandbox

The `test-runner` worker runs generated tests in throwaway containers that it
creates through the Podman API socket (`regforge_podman_socket`, the same
volume WatchDock reads). It is the only service with that socket. The socket
is root-only inside the Podman machine, so this worker runs as root and
consumes only the `tests` queue.

Every test container has no network, no Linux capabilities, the `nobody`
user, `no-new-privileges`, 1.5 GB memory, 512 processes and a time limit, and
is removed afterwards. It carries the label `io.regforge.sandbox=true`.

A repository's dependencies are installed once, with network access, into a
cached image `localhost/regforge-sandbox-py:<hash>` or
`localhost/regforge-sandbox-node:<hash>`. A new hash appears when the
requirements change. Delete old ones with:

```powershell
podman images --filter reference='localhost/regforge-sandbox-*'
podman rmi <image>
```
## Troubleshooting

| Symptom | Fix |
|---|---|
| `Set NEO4J_PASSWORD in .env` | Create the root `.env` from `.env.example`. |
| Neo4j `unauthorized` after changing the password | Neo4j only applies `NEO4J_AUTH` to an empty volume. Use the original password, or `podman volume rm regforge_neo4j_data` (deletes the graph). |
| `migrate` exits non-zero | `podman compose logs migrate`. Usually wrong Supabase credentials in `backend/.env`. |
| backend stays `starting`/`unhealthy` | `curl localhost:8001/health/ready` shows which component failed. |
| worker `unhealthy` | `podman compose logs worker`. Check that Redis is healthy and `backend/secrets` has the GitHub App key. |
| First documentation job is slow | The worker downloads the Qwen3 embedding model (~1.2 GB) into `regforge_hf_cache` on first use. |
| `cannot set on-failure action to restart without a health check` | That container has no health check; start it without `--podman-run-args` (the wrapper does this). |
| The whole Podman machine stops during a build | WSL ran out of memory. Ollama now unloads after 10 idle minutes and Neo4j is capped; for more headroom set `memory=10GB` under `[wsl2]` in `%UserProfile%\.wslconfig`, then `wsl --shutdown`. |
| WatchDock shows no containers | The socket path is wrong for your machine mode. Rootless uses `CONTAINER_SOCKET_DIR=/run/user/1000/podman`. (Mounted as a named bind volume so podman-compose on Windows does not rewrite the path to `C:\run\...`.) |
| Port already in use | Change `BACKEND_PORT` / `WEB_PORT` in `.env`, or stop the host process. |
