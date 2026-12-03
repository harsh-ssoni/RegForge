from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ai_services.test_generation.targets import candidate_targets, select_targets
from app.core.config import settings
from app.models.change_impact_analysis import ChangeImpactAnalysis
from app.models.project import Project
from app.models.test_generation_run import TestGenerationRun

ACTIVE_STATUSES = ("queued", "running")
DEFAULT_SELECTION = 5


class TestGenerationService:
    __test__ = False

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def candidates(analysis: ChangeImpactAnalysis) -> list[dict[str, Any]]:
        candidates = candidate_targets(analysis.result or {})
        selected = 0
        for candidate in candidates:
            candidate["default_selected"] = candidate["supported"] and selected < DEFAULT_SELECTION
            selected += int(candidate["default_selected"])
        return candidates

    def active_for(self, analysis_id: int) -> TestGenerationRun | None:
        return (
            self.db.query(TestGenerationRun)
            .filter(
                TestGenerationRun.impact_analysis_id == analysis_id,
                TestGenerationRun.status.in_(ACTIVE_STATUSES),
            )
            .order_by(TestGenerationRun.id.desc())
            .first()
        )

    def queue(
        self,
        *,
        project: Project,
        analysis: ChangeImpactAnalysis,
        target_ids: list[str] | None,
        user_id: int | None,
    ) -> tuple[TestGenerationRun, bool]:
        """Return (run, created). A run already under way for the same
        analysis is returned instead of starting a second one."""
        if analysis.status != "completed" or not analysis.result:
            raise ValueError("The change analysis has not finished yet.")
        existing = self.active_for(analysis.id)
        if existing is not None:
            return existing, False
        if target_ids is not None and len(target_ids) > settings.TEST_GENERATION_MAX_TARGETS:
            raise ValueError(f"Pick at most {settings.TEST_GENERATION_MAX_TARGETS} targets per run.")
        chosen = select_targets(
            analysis.result, target_ids,
            limit=settings.TEST_GENERATION_MAX_TARGETS if target_ids else DEFAULT_SELECTION,
        )
        if not chosen:
            raise ValueError("None of the selected code can be tested yet (Python, JavaScript and TypeScript are supported).")
        run = TestGenerationRun(
            project_id=project.id,
            impact_analysis_id=analysis.id,
            head_sha=analysis.head_sha,
            base_sha=analysis.base_sha,
            target_ids=[c["target_id"] for c in chosen],
            status="queued",
            stage="queued",
            progress={"done": 0, "total": len(chosen), "label": ""},
            created_by_user_id=user_id,
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        return run, True

    def list_for_project(self, project_id: int, impact_id: int | None = None, limit: int = 30) -> list[TestGenerationRun]:
        query = self.db.query(TestGenerationRun).filter(TestGenerationRun.project_id == project_id)
        if impact_id is not None:
            query = query.filter(TestGenerationRun.impact_analysis_id == impact_id)
        return query.order_by(TestGenerationRun.created_at.desc(), TestGenerationRun.id.desc()).limit(limit).all()

    def get_for_project(self, project_id: int, run_id: int) -> TestGenerationRun | None:
        return (
            self.db.query(TestGenerationRun)
            .filter(TestGenerationRun.id == run_id, TestGenerationRun.project_id == project_id)
            .first()
        )
