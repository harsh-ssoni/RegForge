"""Dependency health checks for every service RegForge relies on.

Used by GET /health/ready (container health check, which WatchDock watches)
and GET /api/monitoring/status (mobile System Health screen).
"""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Callable

import httpx

from app.core.config import settings
from app.observability import metrics

CHECK_TIMEOUT_SECONDS = 3.0


@dataclass
class ComponentHealth:
    name: str
    status: str  # up | degraded | down
    latency_ms: float
    detail: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _check_database() -> str | None:
    from sqlalchemy import text

    from app.supabase_db.connection import engine

    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return None


def _check_redis() -> str | None:
    import redis

    client = redis.from_url(
        settings.REDIS_URL, socket_timeout=CHECK_TIMEOUT_SECONDS, socket_connect_timeout=CHECK_TIMEOUT_SECONDS
    )
    try:
        client.ping()
    finally:
        client.close()
    return None


def _check_qdrant() -> str | None:
    base = (settings.QDRANT_URL or "").rstrip("/")
    response = httpx.get(f"{base}/readyz", timeout=CHECK_TIMEOUT_SECONDS)
    response.raise_for_status()
    return None


def _check_neo4j() -> str | None:
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(
        settings.NEO4J_URI,
        auth=(settings.NEO4J_USERNAME, settings.NEO4J_PASSWORD),
        connection_timeout=CHECK_TIMEOUT_SECONDS,
    )
    try:
        driver.verify_connectivity()
    finally:
        driver.close()
    return None


def _check_ollama() -> str | None:
    """Up if reachable; degraded (via returned detail) if the model is missing."""
    from ai_services.ollama.client import get_ollama_base_url

    base = get_ollama_base_url()
    response = httpx.get(f"{base}/api/tags", timeout=CHECK_TIMEOUT_SECONDS)
    response.raise_for_status()
    names = {m.get("name") for m in response.json().get("models", [])}
    # Check the model generation will actually use: the one selected on the
    # AI Models page (falls back to OLLAMA_MODEL), not just the .env default.
    try:
        from app.services.model_config_service import model_config_service

        active = model_config_service.get_active_model() or settings.OLLAMA_MODEL
    except Exception:
        active = settings.OLLAMA_MODEL
    if active not in names:
        return f"DEGRADED: active model {active} is not pulled"
    return f"active model {active}"


def _check_workers() -> str | None:
    from app.workers.celery_app import celery_app

    with celery_app.connection_for_write() as conn:
        # Fail fast instead of kombu's default connection retries.
        conn.ensure_connection(max_retries=1, timeout=CHECK_TIMEOUT_SECONDS)
        replies = celery_app.control.ping(timeout=1.5, connection=conn)
    if not replies:
        raise RuntimeError("no Celery worker replied to ping")
    return f"{len(replies)} worker(s) online"


CHECKS: dict[str, Callable[[], str | None]] = {
    "database": _check_database,
    "redis": _check_redis,
    "qdrant": _check_qdrant,
    "neo4j": _check_neo4j,
    "ollama": _check_ollama,
    "celery_workers": _check_workers,
}


def _run(name: str, fn: Callable[[], str | None]) -> ComponentHealth:
    started = time.perf_counter()
    try:
        detail = fn()
        status = "up"
        if detail and detail.startswith("DEGRADED: "):
            status, detail = "degraded", detail.removeprefix("DEGRADED: ")
    except Exception as exc:
        status, detail = "down", f"{type(exc).__name__}: {str(exc)[:160]}"
    latency = time.perf_counter() - started
    metrics.DEPENDENCY_UP.labels(component=name).set(0 if status == "down" else 1)
    metrics.DEPENDENCY_LATENCY.labels(component=name).set(latency)
    return ComponentHealth(name=name, status=status, latency_ms=round(latency * 1000, 1), detail=detail)


_DEADLINE_SECONDS = CHECK_TIMEOUT_SECONDS + 2


def check_all(names: list[str] | None = None) -> list[ComponentHealth]:
    """Run checks in parallel with a hard deadline.

    Some clients (notably Celery's broker connection) retry internally and
    can block far longer than CHECK_TIMEOUT_SECONDS; a check that misses the
    deadline is reported as down instead of hanging the readiness probe.
    """
    selected = {n: CHECKS[n] for n in (names or CHECKS) if n in CHECKS}
    pool = ThreadPoolExecutor(max_workers=len(selected) or 1)
    futures = {name: pool.submit(_run, name, fn) for name, fn in selected.items()}
    results: list[ComponentHealth] = []
    deadline = time.perf_counter() + _DEADLINE_SECONDS
    for name, future in futures.items():
        try:
            results.append(future.result(timeout=max(0.0, deadline - time.perf_counter())))
        except Exception:
            metrics.DEPENDENCY_UP.labels(component=name).set(0)
            results.append(ComponentHealth(
                name=name, status="down", latency_ms=_DEADLINE_SECONDS * 1000,
                detail=f"no answer within {_DEADLINE_SECONDS:.0f}s",
            ))
    # Don't wait for stragglers; they finish in the background.
    pool.shutdown(wait=False, cancel_futures=True)
    return results


def required_components() -> list[str]:
    """Components whose failure makes the API container 'unhealthy'.

    Defaults to the services the API cannot serve requests without. Override
    with HEALTH_REQUIRED_COMPONENTS (comma separated) to be stricter.
    """
    raw = os.getenv("HEALTH_REQUIRED_COMPONENTS", "database,redis")
    return [part.strip() for part in raw.split(",") if part.strip() in CHECKS]
