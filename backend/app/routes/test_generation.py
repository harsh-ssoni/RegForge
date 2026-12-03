"""Test generation: contract-based tests for a change, run in a sandbox
against the commit before and after it."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.routes.change_impact import _get_owned_project
from app.schemas.test_generation import (
    TestCandidatesResponse,
    TestGenerationDetail,
    TestGenerationQueuedResponse,
    TestGenerationRequest,
    TestGenerationSummary,
)
from app.services.change_impact_service import ChangeImpactService
from app.services.test_generation_service import TestGenerationService
from app.supabase_db.session import get_db
from app.workers.test_generation.dispatch import dispatch_test_generation

router = APIRouter(prefix="/api/projects", tags=["Test Generation"])


def _completed_analysis(db: Session, project_id: int, impact_id: int):
    analysis = ChangeImpactService(db).get_for_project(project_id, impact_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Change analysis not found.")
    return analysis


@router.get("/{project_id}/test-runs/candidates", response_model=TestCandidatesResponse)
def list_test_candidates(project_id: int, impact_id: int, request: Request, db: Session = Depends(get_db)):
    project, _ = _get_owned_project(db, request, project_id)
    analysis = _completed_analysis(db, project.id, impact_id)
    if analysis.status != "completed":
        raise HTTPException(status_code=409, detail="The change analysis has not finished yet.")
    return TestCandidatesResponse(
        impact_id=analysis.id,
        head_sha=analysis.head_sha,
        base_sha=analysis.base_sha,
        candidates=TestGenerationService.candidates(analysis),
        max_targets=settings.TEST_GENERATION_MAX_TARGETS,
    )


@router.post("/{project_id}/test-runs", response_model=TestGenerationQueuedResponse, status_code=202)
def request_test_generation(
    project_id: int,
    body: TestGenerationRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    project, user_id = _get_owned_project(db, request, project_id)
    analysis = _completed_analysis(db, project.id, body.impact_id)
    service = TestGenerationService(db)
    try:
        run, created = service.queue(project=project, analysis=analysis, target_ids=body.target_ids, user_id=user_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if created:
        try:
            dispatch_test_generation(db, run)
        except Exception as exc:
            db.rollback()
            run.status, run.stage = "failed", "failed"
            run.failure_reason = "The test queue is unavailable. Try again shortly."
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            raise HTTPException(status_code=503, detail=run.failure_reason) from exc
    else:
        response.status_code = 200

    summary = TestGenerationSummary.model_validate(run)
    return TestGenerationQueuedResponse(**summary.model_dump(), reused=not created)


@router.get("/{project_id}/test-runs", response_model=list[TestGenerationSummary])
def list_test_runs(project_id: int, request: Request, impact_id: int | None = None, db: Session = Depends(get_db)):
    project, _ = _get_owned_project(db, request, project_id)
    return TestGenerationService(db).list_for_project(project.id, impact_id)


@router.get("/{project_id}/test-runs/{run_id}", response_model=TestGenerationDetail)
def get_test_run(project_id: int, run_id: int, request: Request, db: Session = Depends(get_db)):
    project, _ = _get_owned_project(db, request, project_id)
    run = TestGenerationService(db).get_for_project(project.id, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Test run not found.")
    return run
