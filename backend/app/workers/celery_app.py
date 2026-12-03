import json
import logging
import os

from celery import Celery
from celery.signals import task_failure, task_prerun, task_retry, task_success, worker_ready

from app.core.config import settings
from app.observability import metrics


logger = logging.getLogger(__name__)

celery_app = Celery(
    "reqforge",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.workers.documentation.tasks",
        "app.workers.change_impact.tasks",
        "app.workers.test_generation.tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    timezone="UTC",
    broker_connection_retry_on_startup=True,
)


# ---------------------------------------------------------------------------
# Observability: task lifecycle metrics + a Prometheus endpoint on the worker.
# The worker runs with --pool=solo (one process), so in-process counters are
# exact and a single HTTP server can expose them.
# ---------------------------------------------------------------------------

def _task_name(sender) -> str:
    return getattr(sender, "name", None) or str(sender)


@task_prerun.connect
def _on_task_start(sender=None, **_):
    metrics.CELERY_TASKS.labels(_task_name(sender), "started").inc()


@task_success.connect
def _on_task_success(sender=None, **_):
    metrics.CELERY_TASKS.labels(_task_name(sender), "succeeded").inc()


@task_failure.connect
def _on_task_failure(sender=None, **_):
    metrics.CELERY_TASKS.labels(_task_name(sender), "failed").inc()


@task_retry.connect
def _on_task_retry(sender=None, **_):
    metrics.CELERY_TASKS.labels(_task_name(sender), "retried").inc()


# Two worker roles share the broker (compose.yaml): "main" consumes the
# documentation and impact queues, "tests" consumes only the tests queue.
WORKER_ROLE = os.getenv("WORKER_ROLE", "main")
ROLE_QUEUES = {"main": {"documentation", "impact"}, "tests": {"tests"}}


def _unacked_tags(broker, queues: set[str]) -> list:
    """Delivery tags of messages "taken" (unacknowledged) from ``queues``.

    Kombu's Redis transport keeps them in the "unacked" hash as JSON
    [message, exchange, routing_key]; Celery routes queue X with key X.
    """
    tags = []
    for tag, raw in broker.hgetall("unacked").items():
        try:
            routing_key = json.loads(raw)[2]
        except (ValueError, IndexError, TypeError):
            continue
        if routing_key in queues:
            tags.append(tag)
    return tags


def release_stale_messages(queues: set[str]) -> int:
    """At startup of the only worker of its role, messages from its queues
    still marked "taken" belonged to a predecessor that was killed mid-task.
    Release them (the database jobs are re-dispatched afterwards), leaving
    other roles' in-flight messages alone."""
    import redis as redis_lib

    if os.getenv("WORKER_SINGLE_REPLICA", "true").lower() != "true":
        return 0
    broker = redis_lib.from_url(settings.REDIS_URL, socket_timeout=5)
    try:
        tags = _unacked_tags(broker, queues)
        if tags:
            broker.hdel("unacked", *tags)
            broker.zrem("unacked_index", *tags)
        return len(tags)
    finally:
        broker.close()


def requeue_orphaned_jobs() -> int:
    """Re-dispatch jobs whose Celery message was lost.

    If the Podman machine/Redis stops mid-flight, a job can stay "queued" or
    "running" in PostgreSQL with no message left in Redis, and every later
    Generate request is refused as "already active". When the broker holds
    no pending or unacknowledged documentation messages, any such job is
    certainly orphaned, so it is safe to dispatch it again.
    """
    import redis as redis_lib

    from app.models.documentation_generation_job import DocumentationGenerationJob
    from app.models.documentation_version import DocumentationVersion
    from app.supabase_db.session import SessionLocal
    from app.workers.documentation.dispatch import dispatch_generation_job

    broker = redis_lib.from_url(settings.REDIS_URL, socket_timeout=5)
    try:
        if broker.llen("documentation"):
            return 0  # messages waiting to be consumed; nothing is orphaned
        if _unacked_tags(broker, {"documentation"}):
            return 0  # another live worker owns these messages
    finally:
        broker.close()

    db = SessionLocal()
    requeued = 0
    try:
        jobs = (
            db.query(DocumentationGenerationJob)
            .filter(DocumentationGenerationJob.status.in_(("queued", "running")))
            .all()
        )
        for job in jobs:
            job.status = "queued"
            version = db.get(DocumentationVersion, job.documentation_version_id)
            if version is not None and version.status == "generating":
                version.status = "queued"
            dispatch_generation_job(db, job)  # commits
            requeued += 1
    finally:
        db.close()
    return requeued


def requeue_orphaned_impact_analyses() -> int:
    """Re-dispatch change-impact analyses whose Celery message was lost."""
    import redis as redis_lib

    from app.models.change_impact_analysis import ChangeImpactAnalysis
    from app.supabase_db.session import SessionLocal
    from app.workers.change_impact.dispatch import IMPACT_QUEUE, dispatch_impact_analysis

    broker = redis_lib.from_url(settings.REDIS_URL, socket_timeout=5)
    try:
        if broker.llen(IMPACT_QUEUE) or _unacked_tags(broker, {IMPACT_QUEUE}):
            return 0
    finally:
        broker.close()

    db = SessionLocal()
    requeued = 0
    try:
        analyses = (
            db.query(ChangeImpactAnalysis)
            .filter(ChangeImpactAnalysis.status.in_(("queued", "running")))
            .all()
        )
        for analysis in analyses:
            analysis.status = "queued"
            dispatch_impact_analysis(db, analysis)  # commits
            requeued += 1
    finally:
        db.close()
    return requeued


def requeue_orphaned_test_runs() -> int:
    """Re-dispatch test generation runs whose Celery message was lost."""
    import redis as redis_lib

    from app.models.test_generation_run import TestGenerationRun
    from app.supabase_db.session import SessionLocal
    from app.workers.test_generation.dispatch import TESTS_QUEUE, dispatch_test_generation

    broker = redis_lib.from_url(settings.REDIS_URL, socket_timeout=5)
    try:
        if broker.llen(TESTS_QUEUE) or _unacked_tags(broker, {TESTS_QUEUE}):
            return 0
    finally:
        broker.close()

    db = SessionLocal()
    requeued = 0
    try:
        for run in db.query(TestGenerationRun).filter(TestGenerationRun.status.in_(("queued", "running"))).all():
            run.status = "queued"
            dispatch_test_generation(db, run)  # commits
            requeued += 1
    finally:
        db.close()
    return requeued


def _recover_jobs_in_background() -> None:
    try:
        released = release_stale_messages(ROLE_QUEUES.get(WORKER_ROLE, set()))
        if released:
            logger.warning("Released %s message(s) left by a stopped %s worker.", released, WORKER_ROLE)
    except Exception:
        logger.exception("Releasing stale broker messages failed (worker continues normally).")
    if WORKER_ROLE == "tests":
        try:
            count = requeue_orphaned_test_runs()
            if count:
                logger.warning("Re-dispatched %s orphaned test generation run(s).", count)
        except Exception:
            logger.exception("Orphaned test-run recovery failed (worker continues normally).")
        return
    try:
        count = requeue_orphaned_jobs()
        if count:
            logger.warning("Re-dispatched %s orphaned documentation job(s).", count)
    except Exception:
        logger.exception("Orphaned-job recovery failed (worker continues normally).")
    try:
        count = requeue_orphaned_impact_analyses()
        if count:
            logger.warning("Re-dispatched %s orphaned change-impact analyses.", count)
    except Exception:
        logger.exception("Orphaned impact-analysis recovery failed (worker continues normally).")


HEARTBEAT_FILE = os.getenv("WORKER_HEARTBEAT_FILE", "/tmp/regforge-worker.heartbeat")
HEARTBEAT_INTERVAL_SECONDS = 10


def _heartbeat_loop() -> None:
    import time

    while True:
        try:
            with open(HEARTBEAT_FILE, "w", encoding="utf-8") as fh:
                fh.write(str(time.time()))
        except OSError:
            logger.debug("Could not write worker heartbeat.", exc_info=True)
        time.sleep(HEARTBEAT_INTERVAL_SECONDS)


@worker_ready.connect
def _start_heartbeat(**_):
    """Liveness signal for the container health check.

    With --pool=solo the worker cannot answer control pings while it is
    running a task (documentation generation can take many minutes), so a
    ping-based health check wrongly reported it unhealthy and Podman
    restarted it mid-job. A daemon thread keeps beating while a task runs,
    and stops only if the process dies or deadlocks.
    """
    import threading

    threading.Thread(target=_heartbeat_loop, daemon=True, name="heartbeat").start()


@worker_ready.connect
def _recover_orphaned_jobs(**_):
    # Background thread: never delay or break worker startup.
    import threading

    threading.Thread(target=_recover_jobs_in_background, daemon=True).start()


@worker_ready.connect
def _start_metrics_server(**_):
    port = int(os.getenv("WORKER_METRICS_PORT", "0") or 0)
    if not port:
        return
    from prometheus_client import start_http_server

    try:
        start_http_server(port)
        logger.info("Worker metrics exposed on :%s/metrics", port)
    except OSError:
        logger.exception("Could not start worker metrics server on port %s", port)
