"""Celery task: generate tests for a change and run them in the sandbox."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ai_services.ollama.client import OllamaClient, UserFacingError, get_ollama_base_url
from ai_services.test_generation import (
    PodmanClient,
    SandboxRunner,
    SandboxUnavailable,
    TestGenerationPipeline,
    build_contexts,
    select_targets,
)
from app.auth.github_app import generate_installation_token
from app.core.config import settings
from app.models.change_impact_analysis import ChangeImpactAnalysis
from app.models.github_repositories import GitHubRepository
from app.models.project import Project
from app.models.test_generation_run import TestGenerationRun
from app.services.github_repository_identity import refresh_full_name
from app.services.github_tree_snapshot_service import GitHubTreeSnapshotService
from app.workers.change_impact.tasks import skipped_warning
from app.supabase_db.session import SessionLocal
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

USER_FACING_ERRORS = (UserFacingError, SandboxUnavailable)
GENERATION_MAX_TOKENS = 2048


def _update(run_id: int, **fields) -> None:
    """Write progress in its own short session (the task holds none open)."""
    session = SessionLocal()
    try:
        run = session.get(TestGenerationRun, run_id)
        if run is not None:
            for key, value in fields.items():
                setattr(run, key, value)
            session.commit()
    except Exception:
        session.rollback()
        logger.debug("Could not update test generation run %s", run_id, exc_info=True)
    finally:
        session.close()


def _save_result(run_id: int, result: dict) -> None:
    from sqlalchemy.exc import OperationalError

    for attempt in range(3):
        session = SessionLocal()
        try:
            run = session.get(TestGenerationRun, run_id)
            run.result = result
            run.summary = result["stats"]
            run.status, run.stage = "completed", "completed"
            run.progress = None
            run.completed_at = datetime.now(timezone.utc)
            run.failure_reason = None
            session.commit()
            return
        except OperationalError:
            session.rollback()
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
        finally:
            session.close()


def _require_llm() -> None:
    base = get_ollama_base_url()
    try:
        httpx.get(f"{base}/api/version", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        raise UserFacingError(
            f"The AI model server (Ollama at {base}) is not reachable. Start it, then try again."
        ) from exc


def _generate(system: str, prompt: str) -> str:
    """One completion, retried when the model server fails transiently
    (e.g. Ollama's GPU runner crashing while loading and being restarted)."""
    for attempt in range(3):
        try:
            return OllamaClient().generate(
                system=system, prompt=prompt, temperature=0.2, max_tokens=GENERATION_MAX_TOKENS
            )
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", 500)
            if attempt == 2 or status < 500:
                raise
            logger.warning("Model server error (%s); retrying in %ss.", status, 10 * (attempt + 1))
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("unreachable")


@celery_app.task(bind=True, name="test_generation.run", max_retries=1)
def run_test_generation(self, run_id: int) -> None:
    db = SessionLocal()
    snapshots = GitHubTreeSnapshotService()
    roots: list[Path] = []
    client: PodmanClient | None = None
    try:
        run = db.get(TestGenerationRun, run_id)
        if run is None or run.status == "completed":
            return
        analysis = db.get(ChangeImpactAnalysis, run.impact_analysis_id)
        project = db.get(Project, run.project_id)
        repository = db.get(GitHubRepository, project.repository_id) if project else None
        if analysis is None or not analysis.result:
            raise UserFacingError("The change analysis these tests are for no longer exists.")
        if project is None or repository is None or not repository.is_active:
            raise UserFacingError("The project's repository is no longer connected.")

        run.status, run.stage = "running", "preparing"
        run.attempt_count += 1
        run.started_at = datetime.now(timezone.utc)
        installation_id = repository.installation.installation_id
        head_sha, base_sha = run.head_sha, run.base_sha
        targets = select_targets(analysis.result, run.target_ids, limit=settings.TEST_GENERATION_MAX_TARGETS)
        impact_result = analysis.result
        db.commit()
        if not targets:
            raise UserFacingError("None of the selected code can be tested.")

        # Fail fast, before minutes of downloads and installs.
        _require_llm()
        client = PodmanClient(settings.SANDBOX_SOCKET_PATH)
        client.ping()

        token = asyncio.run(generate_installation_token(installation_id))
        full_name = refresh_full_name(db, repository, token)
        db.commit()
        owner, name = full_name.split("/", 1)

        _update(run_id, stage="snapshots")
        head_root = snapshots.download_snapshot(owner, name, head_sha, token)
        roots.append(head_root)
        skipped = set(snapshots.skipped)
        base_root = None
        if base_sha:
            base_root = snapshots.download_snapshot(owner, name, base_sha, token)
            roots.append(base_root)
            skipped |= set(snapshots.skipped)

        contexts = build_contexts(
            head_root=head_root, base_root=base_root, targets=targets, impact_result=impact_result
        )
        if not contexts:
            raise UserFacingError("The selected code could not be found in the commit's files.")

        def progress(stage: str, done: int, total: int, label: str) -> None:
            _update(run_id, stage=stage, progress={"done": done, "total": total, "label": label[:200]})

        runner = SandboxRunner(
            client,
            python_image=settings.SANDBOX_PYTHON_IMAGE,
            node_image=settings.SANDBOX_NODE_IMAGE,
            test_timeout=settings.SANDBOX_TEST_TIMEOUT_SECONDS,
            install_timeout=settings.SANDBOX_INSTALL_TIMEOUT_SECONDS,
            memory_mb=settings.SANDBOX_MEMORY_MB,
        )
        pipeline = TestGenerationPipeline(
            contexts=contexts, head_root=head_root, base_root=base_root,
            generate=_generate, runner=runner, progress=progress,
        )
        result = pipeline.run()
        result["head_sha"], result["base_sha"] = head_sha, base_sha
        missing = len(targets) - len(contexts)
        if missing:
            result["warnings"].append(f"{missing} selected target(s) were not found in the commit's files.")
        if skipped:
            result["warnings"].append(skipped_warning(skipped).replace("analysed", "copied into the sandbox"))
        _save_result(run_id, result)
    except Exception as exc:
        db.rollback()
        run = db.get(TestGenerationRun, run_id)
        user_facing = isinstance(exc, USER_FACING_ERRORS)
        if run is not None and not user_facing and run.attempt_count < run.max_attempts:
            run.status, run.stage = "queued", "retrying"
            db.commit()
            logger.warning("Test generation %s failed (%s); retrying.", run_id, type(exc).__name__)
            raise self.retry(exc=exc, countdown=30)
        if run is not None:
            run.status, run.stage = "failed", "failed"
            run.progress = None
            run.completed_at = datetime.now(timezone.utc)
            run.failure_reason = str(exc) if user_facing else f"Test generation failed ({type(exc).__name__})."
            db.commit()
        logger.error("Test generation %s failed.", run_id, exc_info=exc)
        if not user_facing:
            raise
    finally:
        for root in roots:
            snapshots.cleanup_snapshot(root.parent.parent)
        if client is not None:
            client.close()
        db.close()
