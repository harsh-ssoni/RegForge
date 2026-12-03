from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.models.change_impact_analysis import ChangeImpactAnalysis
from app.models.project import Project

SHA_PATTERN = re.compile(r"^[0-9a-f]{7,40}$")
ACTIVE_STATUSES = ("queued", "running")


class ChangeImpactService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def normalize_sha(value: str | None, field: str) -> str | None:
        if value is None:
            return None
        sha = value.strip().lower()
        if not SHA_PATTERN.match(sha):
            raise ValueError(f"{field} must be a commit SHA (7-40 hexadecimal characters).")
        return sha

    def find_reusable(self, project_id: int, head_sha: str, requested_base_sha: str | None) -> ChangeImpactAnalysis | None:
        """An analysis of the same comparison that is finished or under way."""
        query = self.db.query(ChangeImpactAnalysis).filter(
            ChangeImpactAnalysis.project_id == project_id,
            ChangeImpactAnalysis.head_sha == head_sha,
            ChangeImpactAnalysis.status.in_(("completed", *ACTIVE_STATUSES)),
        )
        if requested_base_sha is None:
            query = query.filter(ChangeImpactAnalysis.requested_base_sha.is_(None))
        else:
            query = query.filter(ChangeImpactAnalysis.requested_base_sha == requested_base_sha)
        return query.order_by(ChangeImpactAnalysis.created_at.desc(), ChangeImpactAnalysis.id.desc()).first()

    def queue(
        self,
        *,
        project: Project,
        head_sha: str,
        base_sha: str | None = None,
        user_id: int | None = None,
        source: str = "commit",
        pull_request_number: int | None = None,
        force: bool = False,
    ) -> tuple[ChangeImpactAnalysis, bool]:
        """Return (analysis, created). Reuses a matching analysis unless
        ``force`` is set and that analysis is no longer running."""
        head = self.normalize_sha(head_sha, "head_sha")
        base = self.normalize_sha(base_sha, "base_sha")
        if base is not None and base == head:
            raise ValueError("base_sha and head_sha must be different commits.")

        existing = self.find_reusable(project.id, head, base)
        if existing is not None and (not force or existing.status in ACTIVE_STATUSES):
            return existing, False

        analysis = ChangeImpactAnalysis(
            project_id=project.id,
            head_sha=head,
            requested_base_sha=base,
            source=source if base is None or source != "commit" else "compare",
            pull_request_number=pull_request_number,
            status="queued",
            stage="queued",
            created_by_user_id=user_id,
        )
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis, True

    def list_for_project(self, project_id: int, limit: int = 20) -> list[ChangeImpactAnalysis]:
        return (
            self.db.query(ChangeImpactAnalysis)
            .filter(ChangeImpactAnalysis.project_id == project_id)
            .order_by(ChangeImpactAnalysis.created_at.desc(), ChangeImpactAnalysis.id.desc())
            .limit(limit)
            .all()
        )

    def get_for_project(self, project_id: int, analysis_id: int) -> ChangeImpactAnalysis | None:
        return (
            self.db.query(ChangeImpactAnalysis)
            .filter(ChangeImpactAnalysis.id == analysis_id, ChangeImpactAnalysis.project_id == project_id)
            .first()
        )
