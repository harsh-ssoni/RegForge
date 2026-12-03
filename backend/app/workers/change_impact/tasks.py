"""Celery task: run the change-impact engine for one commit or comparison."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from ai_services.change_impact import FileChange, analyze_change
from ai_services.ollama.client import UserFacingError
from app.auth.github_app import generate_installation_token
from app.models.change_impact_analysis import ChangeImpactAnalysis
from app.models.github_repositories import GitHubRepository
from app.models.project import Project
from app.services.github_diff_service import GitHubDiffError, GitHubDiffService
from app.services.github_repository_identity import refresh_full_name
from app.services.github_tree_snapshot_service import GitHubTreeSnapshotService
from app.supabase_db.session import SessionLocal
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def skipped_warning(paths: set[str]) -> str:
    names = sorted(paths)
    shown = ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
    return f"{len(names)} large file(s) over 2 MB were not downloaded or analysed: {shown}."

USER_FACING_ERRORS = (GitHubDiffError, UserFacingError)


def _set_stage(analysis_id: int, stage: str) -> None:
    session = SessionLocal()
    try:
        analysis = session.get(ChangeImpactAnalysis, analysis_id)
        if analysis is not None:
            analysis.stage = stage
            session.commit()
    except Exception:
        session.rollback()
        logger.debug("Could not record stage %s for impact analysis %s", stage, analysis_id)
    finally:
        session.close()


def _save_result(analysis_id: int, *, base_sha: str | None, result: dict) -> None:
    """Persist in a fresh session, retrying on a dropped connection."""
    from sqlalchemy.exc import OperationalError

    for attempt in range(3):
        session = SessionLocal()
        try:
            analysis = session.get(ChangeImpactAnalysis, analysis_id)
            analysis.base_sha = base_sha
            analysis.result = result
            analysis.summary = {**result["stats"], "warnings": len(result["warnings"])}
            analysis.status, analysis.stage = "completed", "completed"
            analysis.completed_at = datetime.now(timezone.utc)
            analysis.failure_reason = None
            session.commit()
            return
        except OperationalError:
            session.rollback()
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
        finally:
            session.close()


def _all_files_as_added(root: Path) -> list[FileChange]:
    """The first commit has no parent: every file is new."""
    return [
        FileChange(path=p.relative_to(root).as_posix(), status="added")
        for p in sorted(root.rglob("*")) if p.is_file()
    ]


@celery_app.task(bind=True, name="change_impact.analyze", max_retries=2)
def analyze_change_impact(self, analysis_id: int) -> None:
    db = SessionLocal()
    snapshots = GitHubTreeSnapshotService()
    diff_service = GitHubDiffService()
    roots: list[Path] = []
    try:
        analysis = db.get(ChangeImpactAnalysis, analysis_id)
        if analysis is None or analysis.status == "completed":
            return
        project = db.get(Project, analysis.project_id)
        repository = db.get(GitHubRepository, project.repository_id) if project else None
        if project is None or repository is None or not repository.is_active:
            raise UserFacingError("The project's repository is no longer connected.")

        analysis.status, analysis.stage = "running", "diff"
        analysis.attempt_count += 1
        analysis.started_at = datetime.now(timezone.utc)
        installation_id = repository.installation.installation_id
        head_sha, requested_base = analysis.head_sha, analysis.requested_base_sha
        db.commit()

        token = asyncio.run(generate_installation_token(installation_id))
        full_name = refresh_full_name(db, repository, token)
        db.commit()  # release the connection before the long steps
        owner, name = full_name.split("/", 1)

        base_sha = requested_base
        if base_sha is None:
            parents = diff_service.get_commit_parents(owner, name, head_sha, token)
            base_sha = parents[0] if parents else None

        file_changes: list[FileChange] | None = None
        if base_sha is not None:
            comparison = diff_service.compare(owner, name, base_sha, head_sha, token)
            file_changes = comparison["files"]
            base_sha = comparison["merge_base_sha"] or base_sha

        _set_stage(analysis_id, "snapshots")
        head_root = snapshots.download_snapshot(owner, name, head_sha, token)
        roots.append(head_root)
        skipped = set(snapshots.skipped)
        base_root = None
        if base_sha is not None:
            base_root = snapshots.download_snapshot(owner, name, base_sha, token)
            roots.append(base_root)
            skipped |= set(snapshots.skipped)
        if file_changes is None:
            file_changes = _all_files_as_added(head_root)

        _set_stage(analysis_id, "analysis")
        report = analyze_change(base_root=base_root, head_root=head_root, file_changes=file_changes,
                                base_sha=base_sha, head_sha=head_sha)
        result = report.to_dict()
        if base_sha is not None and comparison.get("truncated"):
            result["warnings"].append("GitHub listed only the first 3000 changed files.")
        if skipped:
            result["warnings"].append(skipped_warning(skipped))
        _save_result(analysis_id, base_sha=base_sha, result=result)
    except Exception as exc:
        db.rollback()
        analysis = db.get(ChangeImpactAnalysis, analysis_id)
        user_facing = isinstance(exc, USER_FACING_ERRORS)
        if analysis is not None and not user_facing and analysis.attempt_count < analysis.max_attempts:
            analysis.status, analysis.stage = "queued", "retrying"
            db.commit()
            logger.warning("Impact analysis %s failed (%s); retrying.", analysis_id, type(exc).__name__)
            raise self.retry(exc=exc, countdown=30)
        if analysis is not None:
            analysis.status, analysis.stage = "failed", "failed"
            analysis.completed_at = datetime.now(timezone.utc)
            analysis.failure_reason = (
                str(exc) if user_facing else f"Change analysis failed ({type(exc).__name__})."
            )
            db.commit()
        logger.error("Impact analysis %s failed.", analysis_id, exc_info=exc)
        if not user_facing:
            raise
    finally:
        for root in roots:
            snapshots.cleanup_snapshot(root.parent.parent)
        db.close()
