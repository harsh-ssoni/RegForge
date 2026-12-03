"""Commits keep working after the repository owner is renamed on GitHub."""

from app.services import github_repository_identity as identity

from conftest import make_project_with_version, make_user


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self._payload = status, payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("http error")

    def json(self):
        return self._payload


def _repo(db_session):
    from app.models.github_repositories import GitHubRepository

    user = make_user(db_session, username="Harsh-s7-hub")
    project, _ = make_project_with_version(db_session, user)
    return db_session.get(GitHubRepository, project.repository_id)


def test_renamed_owner_is_refreshed_by_repo_id(db_session, monkeypatch):
    repo = _repo(db_session)
    old = repo.full_name
    seen = {}

    def fake_get(url, headers, timeout):
        seen["url"] = url
        return FakeResponse(200, {
            "full_name": "harsh-ssoni/api", "name": "api",
            "owner": {"login": "harsh-ssoni"}, "html_url": "https://github.com/harsh-ssoni/api",
        })

    monkeypatch.setattr(identity.httpx, "get", fake_get)
    assert identity.refresh_full_name(db_session, repo, "tok") == "harsh-ssoni/api"
    assert seen["url"].endswith(f"/repositories/{repo.github_repo_id}")  # looked up by permanent id
    db_session.refresh(repo)
    assert old != repo.full_name == "harsh-ssoni/api"
    assert repo.owner_login == "harsh-ssoni"


def test_github_unreachable_keeps_stored_name(db_session, monkeypatch):
    repo = _repo(db_session)

    def boom(*a, **k):
        raise RuntimeError("network down")

    monkeypatch.setattr(identity.httpx, "get", boom)
    assert identity.refresh_full_name(db_session, repo, "tok") == repo.full_name
