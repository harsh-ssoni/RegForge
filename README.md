<p align="center"><img src="logo-transparent.svg" alt="RegForge" width="120"></p>

# RegForge

Repository-aware documentation generation. Connect a GitHub repository and
RegForge analyses it: an AST knowledge graph goes into Neo4j and semantic code
chunks into Qdrant. It then generates documentation with a local LLM
(`qwen2.5-coder:7b` on Ollama) from hybrid graph and vector context. You review
the result, then approve and commit it from the web dashboard or the mobile app.
The mobile app gets a push notification as soon as a document is ready.

## Architecture

```
 GitHub (App + OAuth + webhooks) ──► FastAPI backend ──► Supabase PostgreSQL (single source of truth)
                                         │   ▲                     ▲
                       Celery task ◄─────┘   │ REST                │
                       (Redis queue)         │                     │
                           │           Next.js web ── Flutter app ◄┘ (FCM push + deep link)
                           ├─► GitHub snapshot → Qdrant (Qwen3 embeddings) + Neo4j graph
                           ├─► Ollama qwen2.5-coder:7b → Markdown documentation version
                           └─► user_notifications row → Firebase Cloud Messaging → phone

 Podman: redis, qdrant, neo4j, ollama, backend, worker, web, watchdock (alerts via ntfy)
```

| Directory | Contents |
|---|---|
| `backend/` | FastAPI API, Celery worker, Alembic migrations, AI services (AST, graph, Qdrant, Ollama) |
| `frontend/web_app/` | Next.js dashboard |
| `frontend/mobile_app/` | Flutter companion app ([README](frontend/mobile_app/README.md)) |
| `compose.yaml` | Full stack for Podman ([docs/PODMAN.md](docs/PODMAN.md)) |
| `docs/MONITORING.md` | WatchDock, health checks and metrics |

## Quick start (Podman)

```powershell
copy .env.example .env
copy backend\.env.example backend\.env      # fill in Supabase + GitHub values
# put the GitHub App private key (and optional Firebase service account) in backend\secrets\
podman machine start
.\scripts\regforge.ps1 up              # build + start (containers self-restart on failed health checks)
.\scripts\regforge.ps1 status          # wait for (healthy)
```

- API: http://localhost:8001 (docs at `/docs`, health at `/health/ready`)
- Web: http://localhost:3000
- WatchDock: http://localhost:9622

## Local development without containers

```powershell
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
# second terminal (Windows needs the solo pool):
celery -A app.workers.celery_app.celery_app worker --loglevel=INFO --queues=documentation -P solo
```

Redis, Qdrant, Neo4j and Ollama can still run in Podman:
`podman compose up -d redis qdrant neo4j ollama ollama-init`.

## Tests

```powershell
cd backend; .\.venv\Scripts\python -m pytest tests
cd frontend\mobile_app; flutter test
```
