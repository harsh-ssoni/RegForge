"""Shared fixtures: an isolated SQLite database and a FastAPI test client.

Settings are filled with dummy values *before* the app is imported, so the
tests never read backend/.env and never touch Supabase, GitHub, Firebase,
Redis, Qdrant, Neo4j or Ollama.
"""

import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

_TEST_ENV = {
    "APP_NAME": "RegForge-Test",
    "ENVIRONMENT": "test",
    "DEBUG": "false",
    "DB_USER": "test",
    "DB_PASSWORD": "test",
    "DB_HOST": "127.0.0.1",
    "DB_PORT": "5432",
    "DB_NAME": "regforge_test",
    "ENCRYPTION_KEY": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
    "GITHUB_OAUTH_CLIENT_ID": "x",
    "GITHUB_OAUTH_CLIENT_SECRET": "x",
    "GITHUB_OAUTH_REDIRECT_URI": "http://localhost/cb",
    "FRONTEND_URL": "http://localhost:3000",
    "SESSION_EXPIRY_DAYS": "7",
    "GITHUB_APP_SLUG": "regforge-test",
    "GITHUB_APP_ID": "1",
    "GITHUB_APP_CLIENT_ID": "x",
    "GITHUB_APP_CLIENT_SECRET": "x",
    "GITHUB_APP_PRIVATE_KEY_PATH": "secrets/none.pem",
    "GITHUB_WEBHOOK_SECRET": "whsec",
    "QDRANT_URL": "http://127.0.0.1:1",
    "QDRANT_COLLECTION": "test",
    "REDIS_URL": "redis://127.0.0.1:1/0",
    "NEO4J_URI": "bolt://127.0.0.1:1",
    "NEO4J_PASSWORD": "test",
    "OLLAMA_BASE_URL": "http://127.0.0.1:1",
    "FIREBASE_CREDENTIALS_PATH": "",
}
os.environ.update(_TEST_ENV)
# Run from a temp cwd so pydantic-settings cannot pick up backend/.env.
os.chdir(Path(__file__).resolve().parent)

from datetime import datetime, timedelta, timezone  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401  (register all tables)
from app.supabase_db.base import Base  # noqa: E402


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    from app.main import app
    from app.supabase_db.session import get_db

    def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def make_user(db, github_id=1001, username="dev"):
    from app.models.user import User

    user = User(github_id=github_id, github_username=username, name=username)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def make_session(db, user):
    from app.services.service_session import create_session

    return create_session(db, user.id)


def make_project_with_version(db, user, *, status="ready", commit="a1b2c3d4e5f6"):
    """User -> installation -> repository -> project -> analysis -> doc -> version."""
    from app.models.documentation_version import DocumentationVersion
    from app.models.github_installation import GitHubInstallation
    from app.models.github_repositories import GitHubRepository
    from app.models.project import Project
    from app.models.project_analysis import ProjectAnalysis
    from app.models.project_documentation import ProjectDocumentation

    inst = GitHubInstallation(
        installation_id=5000 + user.id, user_id=user.id, account_id=user.github_id,
        account_login=user.github_username, account_type="User", is_active=True,
    )
    db.add(inst)
    db.flush()
    repo = GitHubRepository(
        github_repo_id=9000 + user.id, github_installation_id=inst.id, owner_login=user.github_username,
        name="api", full_name=f"{user.github_username}/api", is_private=True,
        html_url=f"https://github.com/{user.github_username}/api", default_branch="main", is_active=True,
    )
    db.add(repo)
    db.flush()
    project = Project(user_id=user.id, repository_id=repo.id, name="API")
    db.add(project)
    db.flush()
    analysis = ProjectAnalysis(project_id=project.id, commit_sha=commit, analysis_number=1, status="completed")
    db.add(analysis)
    db.flush()
    doc = ProjectDocumentation(
        project_id=project.id, document_type="repository", documentation_number=1,
        title="API Repository Documentation", source_analysis_id=analysis.id,
        source_commit_sha=commit, status="active",
    )
    db.add(doc)
    db.flush()
    version = DocumentationVersion(
        documentation_id=doc.id, analysis_id=analysis.id, version_number=1,
        source_commit_sha=commit, status=status, content="# Docs" if status == "ready" else None,
    )
    db.add(version)
    db.commit()
    return project, version
