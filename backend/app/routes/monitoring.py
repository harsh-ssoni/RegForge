"""Health, readiness, metrics and platform-status endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.documentation_generation_job import DocumentationGenerationJob
from app.models.documentation_version import DocumentationVersion
from app.models.project import Project
from app.models.project_documentation import ProjectDocumentation
from app.observability import health
from app.services.service_session import get_current_user
from app.supabase_db.session import get_db

router = APIRouter(tags=["Monitoring"])


@router.get("/health/ready")
def readiness():
    """Deep health check used by the container HEALTHCHECK.

    Returns 503 when a required dependency is down, which flips the
    container to `unhealthy` and makes WatchDock raise an alert.
    """
    required = health.required_components()
    components = health.check_all()
    failing = [c.name for c in components if c.name in required and c.status == "down"]
    body = {
        "status": "unhealthy" if failing else (
            "degraded" if any(c.status != "up" for c in components) else "healthy"
        ),
        "required": required,
        "failing": failing,
        "components": [c.to_dict() for c in components],
    }
    return JSONResponse(body, status_code=503 if failing else 200)


@router.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)


def _sample_sum(metric_name: str, **label_filter: str) -> float:
    total = 0.0
    for family in REGISTRY.collect():
        for sample in family.samples:
            if sample.name != metric_name:
                continue
            if all(sample.labels.get(k) == v for k, v in label_filter.items()):
                total += sample.value
    return total


@router.get("/api/monitoring/status")
def platform_status(request: Request, db: Session = Depends(get_db)):
    """Platform health for the signed-in user (mobile System Health screen)."""
    user = get_current_user(db, request)
    components = health.check_all()

    since = datetime.now(timezone.utc) - timedelta(hours=24)
    job_counts = dict(
        db.query(DocumentationGenerationJob.status, func.count(DocumentationGenerationJob.id))
        .join(DocumentationVersion, DocumentationVersion.id == DocumentationGenerationJob.documentation_version_id)
        .join(ProjectDocumentation, ProjectDocumentation.id == DocumentationVersion.documentation_id)
        .join(Project, Project.id == ProjectDocumentation.project_id)
        .filter(Project.user_id == user.id, DocumentationGenerationJob.created_at >= since)
        .group_by(DocumentationGenerationJob.status)
        .all()
    )

    total_requests = _sample_sum("regforge_http_requests_total")
    server_errors = sum(
        _sample_sum("regforge_http_requests_total", status=str(code)) for code in range(500, 600)
    )
    latency_sum = _sample_sum("regforge_http_request_duration_seconds_sum")
    latency_count = _sample_sum("regforge_http_request_duration_seconds_count")

    return {
        "status": "healthy" if all(c.status == "up" for c in components) else (
            "unhealthy" if any(c.status == "down" for c in components) else "degraded"
        ),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "components": [c.to_dict() for c in components],
        "documentation_jobs_24h": {
            "succeeded": job_counts.get("succeeded", 0),
            "failed": job_counts.get("failed", 0),
            "running": job_counts.get("running", 0),
            "queued": job_counts.get("queued", 0),
        },
        "api": {
            # Counters are per API process since its last restart.
            "requests_total": int(total_requests),
            "server_errors_total": int(server_errors),
            "error_rate": round(server_errors / total_requests, 4) if total_requests else 0.0,
            "avg_latency_ms": round(latency_sum / latency_count * 1000, 1) if latency_count else 0.0,
            "mobile_requests_total": int(_sample_sum("regforge_http_requests_total", client="mobile")),
        },
    }
