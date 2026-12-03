from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from app.auth.github_app import generate_installation_token
from app.documentation.services.context_builder import DocumentationContextBuilder
from app.models.documentation_generation_job import DocumentationGenerationJob
from app.models.documentation_version import DocumentationVersion
from app.models.github_repositories import GitHubRepository
from app.models.project import Project
from app.models.project_analysis import ProjectAnalysis
from app.models.project_documentation import ProjectDocumentation
from app.services.github_repository_snapshot_service import GitHubRepositorySnapshotService
from app.services.github_repository_identity import refresh_full_name
from app.supabase_db.session import SessionLocal
from app.workers.celery_app import celery_app
from ai_services.ollama.client import OllamaClient, UserFacingError
from ai_services.qdrant.revision_indexing_service import index_revision_snapshot
from app.core.config import settings
from app.services.model_config_service import model_config_service
from app.notifications.service import notify_documentation_result
from app.observability import metrics

logger = logging.getLogger(__name__)


def _notify(job_id: int, version_id: int, *, succeeded: bool) -> None:
    """Record + push the completion notification without ever failing the task.

    Uses its own session so a notification problem cannot roll back the
    documentation result that was just committed.
    """
    db = SessionLocal()
    try:
        notify_documentation_result(db, version_id, succeeded=succeeded)
    except Exception:
        db.rollback()
        logger.exception("Notification for documentation job %s failed.", job_id)
    finally:
        db.close()


# Dynamically loads the active system prompt directive from model_config_service.
# When saved or modified in the UI, tasks immediately use the updated directive.
def get_system_prompt() -> str:
    return model_config_service.get_hyperparameters().get("system_prompt", "")


# Note: the prompt is resolved per task (get_system_prompt()), never at import
# time. An import-time lookup queried the database while the worker was
# starting, so an unreachable database stalled worker startup.



def _set_stage(version_id: int, stage: str) -> None:
    """Record the current step (shown in the app) in a short, separate
    transaction; never fails the job."""
    session = SessionLocal()
    try:
        version = session.get(DocumentationVersion, version_id)
        if version is not None:
            version.generation_metadata = {**(version.generation_metadata or {}), "stage": stage}
            session.commit()
    except Exception:
        session.rollback()
        logger.debug("Could not record stage %s for version %s", stage, version_id)
    finally:
        session.close()


def _save_generated(job_id: int, version_id: int, *, content: str, model_name: str) -> None:
    """Persist a finished document in a fresh session, retrying briefly on a
    dropped connection: the document took minutes of LLM time to produce, so
    a transient network error must not throw it away."""
    from sqlalchemy.exc import OperationalError

    for attempt in range(3):
        session = SessionLocal()
        try:
            job = session.get(DocumentationGenerationJob, job_id)
            version = session.get(DocumentationVersion, version_id)
            document = session.get(ProjectDocumentation, version.documentation_id)
            now = datetime.now(timezone.utc)
            version.ai_generated_content = content
            version.content = content
            version.status = "ready"
            version.model_name = model_name
            document.source_analysis_id = version.analysis_id
            document.source_commit_sha = version.source_commit_sha
            document.status = "active"
            document.last_generated_at = now
            job.status, job.completed_at = "succeeded", now
            session.commit()
            return
        except OperationalError:
            session.rollback()
            if attempt == 2:
                raise
            logger.warning("Saving documentation for job %s hit a dropped connection; retrying.", job_id)
            time.sleep(2 * (attempt + 1))
        finally:
            session.close()


@celery_app.task(bind=True, name="documentation.generate", max_retries=2)
def generate_documentation(self, job_id: int) -> None:
    db = SessionLocal()
    snapshot_service = GitHubRepositorySnapshotService()
    snapshot_root: Path | None = None
    started = time.perf_counter()
    try:
        job = db.query(DocumentationGenerationJob).filter_by(id=job_id).first()
        if not job or job.status in ("succeeded", "cancelled"):
            return
        version = db.query(DocumentationVersion).filter_by(id=job.documentation_version_id).first()
        if not version:
            raise RuntimeError("Documentation version is no longer available.")
        document = db.query(ProjectDocumentation).filter_by(id=version.documentation_id).first()
        analysis = db.query(ProjectAnalysis).filter_by(id=version.analysis_id).first()
        project = db.query(Project).filter_by(id=document.project_id).first()
        repository = db.query(GitHubRepository).filter_by(id=project.repository_id).first()
        if not all((document, analysis, project, repository)) or analysis.status != "completed" or not repository.is_active:
            raise RuntimeError("Documentation job source is no longer available.")

        job.status, job.attempt_count, job.started_at = "running", job.attempt_count + 1, datetime.now(timezone.utc)
        version.status = "generating"
        db.commit()

        # Capture what the long steps need, then end the transaction so no
        # database connection is held for the many minutes of download,
        # indexing and LLM inference. (A connection held idle that long was
        # dropped by Supabase's pooler and the final save failed with
        # "SSL error: unexpected eof", throwing away a finished document.)
        installation_id = repository.installation.installation_id
        full_name, github_repo_id = repository.full_name, repository.github_repo_id
        project_id, repository_id = project.id, repository.id
        analysis_id, commit_sha = analysis.id, analysis.commit_sha
        version_id = version.id
        db.commit()

        _set_stage(version_id, "snapshot")
        token = asyncio.run(generate_installation_token(installation_id))
        full_name = refresh_full_name(db, repository, token)
        db.commit()  # release the connection again before the long steps
        owner, name = full_name.split("/", 1)
        snapshot_root = snapshot_service.download_snapshot(owner, name, commit_sha, token)
        _set_stage(version_id, "indexing")
        index_revision_snapshot(project_id=project_id, repository_id=repository_id, github_repository_id=github_repo_id, analysis_id=analysis_id, commit_sha=commit_sha, snapshot_root=snapshot_root)
        _set_stage(version_id, "retrieval")
        context = DocumentationContextBuilder().build(project_id=project_id, repository_id=repository_id, analysis_id=analysis_id, commit_sha=commit_sha)

        active_params = model_config_service.get_hyperparameters()
        active_model = model_config_service.get_active_model()
        system_directive = active_params.get("system_prompt") or get_system_prompt()

        _set_stage(version_id, "writing")
        content = OllamaClient().generate(
            system=system_directive,
            prompt=f"Generate complete repository documentation for commit {commit_sha}.\n\n{context}",
            model=active_model,
            temperature=active_params.get("temperature", 0.20),
            top_p=active_params.get("top_p", 0.85),
            max_tokens=active_params.get("max_output_tokens", 4096),
        )

        _save_generated(job_id, version_id, content=content, model_name=active_model)
        metrics.DOC_JOBS.labels(outcome="succeeded").inc()
        metrics.DOC_JOB_DURATION.observe(time.perf_counter() - started)
        _notify(job_id, version_id, succeeded=True)
    except Exception as exc:
        db.rollback()
        job = db.query(DocumentationGenerationJob).filter_by(id=job_id).first()
        version = db.query(DocumentationVersion).filter_by(id=job.documentation_version_id).first() if job else None
        if job and job.attempt_count < job.max_attempts:
            job.status = "queued"
            job.error_code = type(exc).__name__
            job.error_message = "Generation attempt failed; retry scheduled."
            if version: version.status = "queued"
            db.commit()
            metrics.DOC_JOBS.labels(outcome="retried").inc()
            logger.warning("Documentation job %s attempt failed (%s); retrying.", job_id, type(exc).__name__)
            raise self.retry(exc=exc, countdown=30)
        if job:
            job.status, job.completed_at = "failed", datetime.now(timezone.utc)
            job.error_code, job.error_message = type(exc).__name__, "Documentation generation failed."
        if version:
            version.status = "failed"
            # Only messages written for users are shown; anything else is
            # reduced to its class name so internal details never leak.
            version.failure_reason = (
                str(exc) if isinstance(exc, UserFacingError)
                else f"Documentation generation failed ({type(exc).__name__})."
            )
        db.commit()
        metrics.DOC_JOBS.labels(outcome="failed").inc()
        metrics.DOC_JOB_DURATION.observe(time.perf_counter() - started)
        logger.error("Documentation job %s failed permanently.", job_id, exc_info=exc)
        if version:
            _notify(job_id, version.id, succeeded=False)
        raise
    finally:
        if snapshot_root:
            snapshot_service.cleanup_snapshot(snapshot_root.parent.parent)
        db.close()
