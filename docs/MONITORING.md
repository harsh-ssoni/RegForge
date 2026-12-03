# Monitoring RegForge (WatchDock)

RegForge does not use Grafana. Monitoring has three layers, each doing what
it is actually capable of.

## 1. WatchDock: container availability and phone alerts

[WatchDock](https://github.com/cobanov/watchdock) (`ghcr.io/cobanov/watchdock`)
runs as the `watchdock` service. It watches every container on the Podman
socket and sends an [ntfy](https://ntfy.sh) push to your phone when a container:

- **crashes** (exits non-zero),
- turns **unhealthy** (its health check fails),
- **recovers**, **stops** or **starts**.

What WatchDock does *not* do: metrics, dashboards over time, tracing or log
search. It is a watchdog, not an observability stack.

> **Podman caveat (verified):** Podman's Docker-compatible API does not expose
> health status, so WatchDock never shows "unhealthy" on its own. RegForge
> starts containers with `--health-on-failure=restart` (`scripts/regforge.ps1`).
> A failing health check therefore restarts the container, and WatchDock
> alerts on that stop/start. Tested: an always-failing probe container was
> restarted by Podman and reported by WatchDock within ~20s.

### What "unhealthy" means for each RegForge service

The health checks in `compose.yaml` make WatchDock alerts meaningful:

| Container | Health check | Unhealthy when |
|---|---|---|
| backend | `GET /health/ready` | PostgreSQL or Redis is unreachable (configurable via `HEALTH_REQUIRED_COMPONENTS`) |
| worker | `celery inspect ping` | the documentation worker stops consuming tasks |
| redis | `redis-cli ping` | Redis is down |
| qdrant | `GET /readyz` | vector store not ready |
| neo4j | `cypher-shell RETURN 1` | graph DB down or auth broken |
| ollama | `ollama list` | LLM daemon down |
| web | `GET /` | dashboard not serving |

### Setup

1. `podman compose up -d watchdock`
2. Open http://localhost:9622 (bound to localhost because the dashboard has no login).
3. Under notification settings, keep the generated ntfy topic or set your own.
4. Install the **ntfy** app on your phone and subscribe to the same topic.
5. Add ignore patterns `regforge-migrate` and `regforge-ollama-init`. These
   one-shot containers exit by design, and you don't want "stopped" alerts for them.
6. Test it with `podman stop regforge-redis`: a "stopped" alert should arrive,
   then a "started" alert after `podman start regforge-redis`.

Settings persist in the `regforge_watchdock_data` volume (`/data/config.json`).

## 2. Health and metrics endpoints (FastAPI + Celery)

| Endpoint | What it reports |
|---|---|
| `GET /health` | Liveness (process up) |
| `GET /health/ready` | Status and latency of PostgreSQL, Redis, Qdrant, Neo4j, Ollama (including whether the configured model is pulled) and Celery workers. Returns 503 if a required component is down. |
| `GET /metrics` | Prometheus text format (API) |
| `:9808/metrics` | Prometheus text format (worker) |

Metrics exposed:

- `regforge_http_requests_total{method,route,status,client}`: request count;
  `client` separates `mobile`, `web`, `github_actions` and `github_webhook`.
- `regforge_http_request_duration_seconds`: API latency histogram.
- `regforge_documentation_jobs_total{outcome}`: succeeded / failed / retried.
- `regforge_documentation_job_duration_seconds`: end-to-end generation time.
- `regforge_celery_tasks_total{task,event}`: task lifecycle.
- `regforge_ollama_requests_total{model,outcome}`, `regforge_ollama_request_duration_seconds`.
- `regforge_push_notifications_total{outcome}`: FCM sent / error / invalid_token / no_devices / disabled.
- `regforge_dependency_up{component}`, `regforge_dependency_check_seconds{component}`.

Any Prometheus-compatible scraper can collect these. None is bundled, by design.

## 3. In-app System Health (mobile)

Profile → **System Health** calls `GET /api/monitoring/status`. It shows the
component status above, documentation job outcomes for the signed-in user over
the last 24 hours, and the API request count, 5xx error rate and average latency.

## Logs

Every service logs to stdout:

```powershell
podman compose logs -f backend worker
```

The API logs every 5xx response and any request slower than 5 seconds,
tagged with its route template and client type.
