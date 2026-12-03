"""The Celery task notifies once on success and once on final failure."""

from types import SimpleNamespace

import pytest

from app.models.documentation_generation_job import DocumentationGenerationJob

from conftest import make_project_with_version, make_user


@pytest.fixture()
def task_env(db_session, monkeypatch):
    from app.workers.documentation import tasks

    user = make_user(db_session)
    project, version = make_project_with_version(db_session, user, status="queued")
    job = DocumentationGenerationJob(documentation_version_id=version.id, status="queued")
    db_session.add(job)
    db_session.commit()

    # The task closes its session; keep the test session usable afterwards.
    monkeypatch.setattr(db_session, "close", lambda: None)
    monkeypatch.setattr(tasks, "SessionLocal", lambda: db_session)

    notified = []
    monkeypatch.setattr(tasks, "_notify", lambda job_id, version_id, succeeded: notified.append((version_id, succeeded)))

    async def token(_):
        return "ghs_token"

    monkeypatch.setattr(tasks, "generate_installation_token", token)
    monkeypatch.setattr(tasks, "index_revision_snapshot", lambda **k: None)
    monkeypatch.setattr(
        tasks, "DocumentationContextBuilder", lambda: SimpleNamespace(build=lambda **k: "CONTEXT")
    )
    snapshot = SimpleNamespace(
        download_snapshot=lambda *a: None,
        cleanup_snapshot=lambda *a: None,
    )
    monkeypatch.setattr(tasks, "GitHubRepositorySnapshotService", lambda: snapshot)
    monkeypatch.setattr(
        tasks.model_config_service, "get_hyperparameters", lambda: {"system_prompt": "x", "temperature": 0.2}
    )
    monkeypatch.setattr(tasks.model_config_service, "get_active_model", lambda: "qwen2.5-coder:7b")
    return SimpleNamespace(tasks=tasks, db=db_session, job=job, version=version, notified=notified)


def test_success_notifies_ready(task_env, monkeypatch):
    monkeypatch.setattr(
        task_env.tasks, "OllamaClient", lambda: SimpleNamespace(generate=lambda **k: "# Generated docs")
    )
    task_env.tasks.generate_documentation.run(task_env.job.id)

    task_env.db.refresh(task_env.version)
    assert task_env.version.status == "ready"
    assert task_env.version.content == "# Generated docs"
    assert task_env.notified == [(task_env.version.id, True)]


def test_final_failure_notifies_failed_with_safe_reason(task_env, monkeypatch):
    def boom(**k):
        raise ConnectionError("ollama unreachable at http://internal:11434 with secret")

    monkeypatch.setattr(task_env.tasks, "OllamaClient", lambda: SimpleNamespace(generate=boom))
    # Exhaust retries so this attempt is the final one.
    task_env.job.attempt_count = task_env.job.max_attempts
    task_env.db.commit()

    with pytest.raises(ConnectionError):
        task_env.tasks.generate_documentation.run(task_env.job.id)

    task_env.db.refresh(task_env.version)
    assert task_env.version.status == "failed"
    assert task_env.version.failure_reason == "Documentation generation failed (ConnectionError)."
    assert "secret" not in task_env.version.failure_reason
    assert task_env.notified == [(task_env.version.id, False)]


def test_retryable_failure_does_not_notify(task_env, monkeypatch):
    def boom(**k):
        raise TimeoutError("slow")

    monkeypatch.setattr(task_env.tasks, "OllamaClient", lambda: SimpleNamespace(generate=boom))

    class Retry(Exception):
        pass

    monkeypatch.setattr(
        task_env.tasks.generate_documentation, "retry", lambda exc, countdown: Retry()
    )
    with pytest.raises(Retry):
        task_env.tasks.generate_documentation.run(task_env.job.id)

    task_env.db.refresh(task_env.version)
    assert task_env.version.status == "queued"
    assert task_env.notified == []


def test_missing_model_gives_actionable_failure_reason(task_env, monkeypatch):
    from ai_services.ollama.client import ModelNotAvailableError

    def missing(**k):
        raise ModelNotAvailableError("The AI model 'llama3.1:8b' is not installed in Ollama. Pull it.")

    monkeypatch.setattr(task_env.tasks, "OllamaClient", lambda: SimpleNamespace(generate=missing))
    task_env.job.attempt_count = task_env.job.max_attempts
    task_env.db.commit()
    with pytest.raises(ModelNotAvailableError):
        task_env.tasks.generate_documentation.run(task_env.job.id)
    task_env.db.refresh(task_env.version)
    assert "llama3.1:8b" in task_env.version.failure_reason
    assert "not installed" in task_env.version.failure_reason
