"""Change-impact analyses: the shared engine behind Code Review and Test
Generation. One analysis describes what a commit (or a base...head
comparison) changed and which other code may be affected by it."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.models.project import Project
from app.schemas.change_impact import (
    ChangeImpactDetail,
    ChangeImpactQueuedResponse,
    ChangeImpactRequest,
    ChangeImpactSummary,
)
from app.services.change_impact_service import ChangeImpactService
from app.services.service_session import get_current_user
from app.supabase_db.session import get_db
from app.workers.change_impact.dispatch import dispatch_impact_analysis

router = APIRouter(prefix="/api/projects", tags=["Change Impact"])


def _get_owned_project(db: Session, request: Request, project_id: int) -> tuple[Project, int]:
    current_user = get_current_user(db, request)
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.user_id == current_user.id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project, current_user.id


@router.post("/{project_id}/impact", response_model=ChangeImpactQueuedResponse, status_code=202)
def request_change_impact(
    project_id: int,
    body: ChangeImpactRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    project, user_id = _get_owned_project(db, request, project_id)
    service = ChangeImpactService(db)
    try:
        analysis, created = service.queue(
            project=project, head_sha=body.head_sha, base_sha=body.base_sha,
            user_id=user_id, force=body.force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if created:
        try:
            dispatch_impact_analysis(db, analysis)
        except Exception as exc:
            db.rollback()
            analysis.status, analysis.stage = "failed", "failed"
            analysis.failure_reason = "The analysis queue is unavailable. Try again shortly."
            analysis.completed_at = datetime.now(timezone.utc)
            db.commit()
            raise HTTPException(status_code=503, detail=analysis.failure_reason) from exc
    elif analysis.status == "completed":
        response.status_code = 200

    summary = ChangeImpactSummary.model_validate(analysis)
    return ChangeImpactQueuedResponse(**summary.model_dump(), reused=not created)


@router.get("/{project_id}/impact", response_model=list[ChangeImpactSummary])
def list_change_impacts(project_id: int, request: Request, db: Session = Depends(get_db)):
    project, _ = _get_owned_project(db, request, project_id)
    return ChangeImpactService(db).list_for_project(project.id)


@router.get("/{project_id}/impact/{impact_id}", response_model=ChangeImpactDetail)
def get_change_impact(project_id: int, impact_id: int, request: Request, db: Session = Depends(get_db)):
    project, _ = _get_owned_project(db, request, project_id)
    analysis = ChangeImpactService(db).get_for_project(project.id, impact_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Change analysis not found.")
    return analysis
