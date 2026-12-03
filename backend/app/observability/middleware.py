"""Request metrics + structured access logging for the FastAPI app."""

from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request

from app.observability import metrics

logger = logging.getLogger("regforge.access")

# Don't measure the scrape/probe endpoints themselves.
_SKIP_PATHS = {"/metrics", "/health", "/health/ready"}


def _client_label(request: Request) -> str:
    # The Flutter app sends X-RegForge-Client: mobile/<version>.
    client = request.headers.get("x-regforge-client", "")
    if client.startswith("mobile"):
        return "mobile"
    if request.headers.get("authorization", "").startswith("Bearer rf_proj_"):
        return "github_actions"
    if request.url.path.startswith("/api/webhooks"):
        return "github_webhook"
    return "web"


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def record_request(request: Request, call_next):
        if request.url.path in _SKIP_PATHS:
            return await call_next(request)

        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            elapsed = time.perf_counter() - started
            # Use the route template (/api/projects/{project_id}) rather than
            # the raw path to keep label cardinality bounded.
            route = getattr(request.scope.get("route"), "path", None) or "unmatched"
            client = _client_label(request)
            metrics.HTTP_REQUESTS.labels(request.method, route, str(status), client).inc()
            metrics.HTTP_LATENCY.labels(request.method, route, client).observe(elapsed)
            if status >= 500 or elapsed > 5:
                logger.warning(
                    "%s %s -> %s in %.0fms client=%s",
                    request.method, route, status, elapsed * 1000, client,
                )
