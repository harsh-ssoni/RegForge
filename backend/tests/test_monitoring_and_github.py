"""Health/readiness, metrics, auth on model control, and GitHub token handling."""

import asyncio
from datetime import datetime, timezone

import pytest

from app.observability import health

from conftest import make_session, make_user


@pytest.fixture()
def fake_checks(monkeypatch):
    states = {name: None for name in health.CHECKS}

    def build(name):
        def check():
            value = states[name]
            if isinstance(value, Exception):
                raise value
            return value
        return check

    monkeypatch.setattr(health, "CHECKS", {name: build(name) for name in states})
    return states


def test_readiness_healthy(client, fake_checks):
    r = client.get("/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "healthy"
    assert {c["name"] for c in body["components"]} == set(fake_checks)


def test_readiness_503_when_required_dependency_down(client, fake_checks):
    fake_checks["database"] = ConnectionError("db unreachable")
    r = client.get("/health/ready")
    assert r.status_code == 503
    assert r.json()["failing"] == ["database"]


def test_readiness_degraded_but_200_for_optional_dependency(client, fake_checks):
    fake_checks["ollama"] = "DEGRADED: model qwen2.5-coder:7b is not pulled"
    fake_checks["neo4j"] = RuntimeError("down")
    r = client.get("/health/ready")
    assert r.status_code == 200
    comps = {c["name"]: c for c in r.json()["components"]}
    assert comps["ollama"]["status"] == "degraded"
    assert comps["neo4j"]["status"] == "down"
    assert r.json()["status"] == "degraded"


def test_required_components_env(monkeypatch):
    monkeypatch.setenv("HEALTH_REQUIRED_COMPONENTS", "database, neo4j ,bogus")
    assert health.required_components() == ["database", "neo4j"]


def test_metrics_endpoint_counts_requests_by_client(client):
    client.get("/health")
    client.get("/", headers={"X-RegForge-Client": "mobile/1.1.0"})
    text = client.get("/metrics").text
    assert "regforge_http_requests_total" in text
    assert 'client="mobile"' in text
    assert 'route="/"' in text


def test_monitoring_status_requires_auth_and_reports(client, db_session, fake_checks):
    assert client.get("/api/monitoring/status").status_code == 401
    user = make_user(db_session)
    headers = {"Authorization": f"Bearer {make_session(db_session, user)}"}
    body = client.get("/api/monitoring/status", headers=headers).json()
    assert body["status"] == "healthy"
    assert body["documentation_jobs_24h"] == {"succeeded": 0, "failed": 0, "running": 0, "queued": 0}
    assert "error_rate" in body["api"]


def test_model_control_endpoints_require_session(client):
    # Previously unauthenticated: anyone could switch or pull models.
    assert client.get("/api/models").status_code == 401
    assert client.post("/api/models/active", json={"model_name": "x"}).status_code == 401
    assert client.post("/api/models/pull", json={"model_name": "x"}).status_code == 401


def test_backfill_uses_installation_token_string(db_session, monkeypatch):
    """Regression: generate_installation_token returns str, not {"token": ...}."""
    from app.models.github_installation import GitHubInstallation
    from app.models.github_repositories import GitHubRepository
    from app.services import github_activity_backfill_service as svc

    user = make_user(db_session)
    inst = GitHubInstallation(installation_id=77, user_id=user.id, account_id=1, account_login="dev",
                              account_type="User", is_active=True)
    db_session.add(inst)
    db_session.flush()
    repo = GitHubRepository(github_repo_id=1, github_installation_id=inst.id, owner_login="dev", name="api",
                            full_name="dev/api", html_url="https://github.com/dev/api", is_active=True)
    db_session.add(repo)
    db_session.commit()

    async def fake_token(installation_id):
        assert installation_id == 77
        return "ghs_plain_string_token"

    seen = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return [{"commit": {"author": {"date": "2026-11-30T10:00:00Z"}}}]

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, headers, params):
            seen["auth"] = headers["Authorization"]
            return FakeResponse()

    monkeypatch.setattr(svc, "generate_installation_token", fake_token)
    monkeypatch.setattr(svc.httpx, "AsyncClient", FakeClient)

    result = asyncio.run(svc.backfill_repository_activity(db_session, repo))
    assert seen["auth"] == "Bearer ghs_plain_string_token"
    assert result == datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)


def test_neo4j_client_reads_settings(monkeypatch):
    from ai_services.graph import neo4j_client

    captured = {}

    def fake_driver(uri, auth, **kwargs):
        captured.update(uri=uri, auth=auth)

        class D:
            def close(self):
                pass
        return D()

    monkeypatch.setattr(neo4j_client.GraphDatabase, "driver", fake_driver)
    neo4j_client.Neo4jClient()
    assert captured["uri"] == "bolt://127.0.0.1:1"
    assert captured["auth"] == ("neo4j", "test")
