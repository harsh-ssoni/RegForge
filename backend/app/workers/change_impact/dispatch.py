from __future__ import annotations

from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.change_impact_analysis import ChangeImpactAnalysis

IMPACT_QUEUE = "impact"


def dispatch_impact_analysis(db: Session, analysis: ChangeImpactAnalysis) -> str:
    """Assign a stable Celery id and enqueue the analysis."""
    from app.workers.change_impact.tasks import analyze_change_impact

    task_id = str(uuid4())
    analysis.celery_task_id = task_id
    db.commit()
    analyze_change_impact.apply_async(args=[analysis.id], task_id=task_id, queue=IMPACT_QUEUE)
    return task_id
