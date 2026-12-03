from __future__ import annotations

from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.test_generation_run import TestGenerationRun

# Consumed only by the test-runner worker, the one container that can reach
# the Podman API (see compose.yaml).
TESTS_QUEUE = "tests"


def dispatch_test_generation(db: Session, run: TestGenerationRun) -> str:
    from app.workers.test_generation.tasks import run_test_generation

    task_id = str(uuid4())
    run.celery_task_id = task_id
    db.commit()
    run_test_generation.apply_async(args=[run.id], task_id=task_id, queue=TESTS_QUEUE)
    return task_id
