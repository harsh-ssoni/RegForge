"""Prometheus metric definitions shared by the API and the Celery worker.

Exposed as plain Prometheus text at GET /metrics (API) and on
WORKER_METRICS_PORT (worker). Any Prometheus-compatible scraper can read
them; RegForge itself summarises them at GET /api/monitoring/status.
"""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "regforge_http_requests_total",
    "HTTP requests handled by the API.",
    ["method", "route", "status", "client"],
)

HTTP_LATENCY = Histogram(
    "regforge_http_request_duration_seconds",
    "HTTP request latency.",
    ["method", "route", "client"],
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)

DOC_JOBS = Counter(
    "regforge_documentation_jobs_total",
    "Documentation generation job outcomes.",
    ["outcome"],  # succeeded | failed | retried
)

DOC_JOB_DURATION = Histogram(
    "regforge_documentation_job_duration_seconds",
    "End-to-end documentation generation time per attempt.",
    buckets=(10, 30, 60, 120, 300, 600, 900, 1800),
)

CELERY_TASKS = Counter(
    "regforge_celery_tasks_total",
    "Celery task lifecycle events.",
    ["task", "event"],  # started | succeeded | failed | retried
)

OLLAMA_REQUESTS = Counter(
    "regforge_ollama_requests_total",
    "Ollama inference requests.",
    ["model", "outcome"],  # success | error
)

OLLAMA_LATENCY = Histogram(
    "regforge_ollama_request_duration_seconds",
    "Ollama inference latency.",
    ["model"],
    buckets=(1, 5, 15, 30, 60, 120, 300, 600, 900),
)

PUSH_NOTIFICATIONS = Counter(
    "regforge_push_notifications_total",
    "Mobile push delivery outcomes.",
    ["outcome"],  # sent | error | invalid_token | no_devices | disabled
)

DEPENDENCY_UP = Gauge(
    "regforge_dependency_up",
    "1 if the dependency answered its last health check, else 0.",
    ["component"],
)

DEPENDENCY_LATENCY = Gauge(
    "regforge_dependency_check_seconds",
    "Latency of the last health check per dependency.",
    ["component"],
)
