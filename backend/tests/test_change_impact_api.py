"""Change-impact API, worker task and Neo4j relation writer."""

from pathlib import Path

import pytest

from ai_services.change_impact.models import FileChange
from conftest import make_project_with_version, make_session, make_user

HEAD = "a" * 40
BASE = "b" * 40


@pytest.fixture()
def owner(db_session):
    user = make_user(db_session)
    project, _ = make_project_with_version(db_session, user)
    headers = {"Authorization": f"Bearer {make_session(db_session, user)}"}
    return user, project, headers


@pytest.fixture()
def dispatched(monkeypatch):
    from app.routes import change_impact as route

    sent = []

    def fake_dispatch(db, analysis):
        analysis.celery_task_id = f"task-{analysis.id}"
        db.commit()
        sent.append(analysis.id)

    monkeypatch.setattr(route, "dispatch_impact_analysis", fake_dispatch)
    return sent


def test_request_queues_once_and_reuses_the_running_analysis(client, owner, dispatched):
    _, project, headers = owner
    first = client.post(f"/api/projects/{project.id}/impact", json={"head_sha": HEAD.upper()}, headers=headers)
    assert first.status_code == 202, first.text
    body = first.json()
    assert body["status"] == "queued" and body["reused"] is False
    assert body["head_sha"] == HEAD and body["source"] == "commit"

    again = client.post(f"/api/projects/{project.id}/impact", json={"head_sha": HEAD}, headers=headers)
    assert again.status_code == 202
    assert again.json()["id"] == body["id"] and again.json()["reused"] is True
    assert dispatched == [body["id"]]


def test_explicit_base_is_a_separate_comparison(client, owner, dispatched):
    _, project, headers = owner
    client.post(f"/api/projects/{project.id}/impact", json={"head_sha": HEAD}, headers=headers)
    compare = client.post(f"/api/projects/{project.id}/impact",
                          json={"head_sha": HEAD, "base_sha": BASE}, headers=headers)
    assert compare.status_code == 202
    assert compare.json()["source"] == "compare"
    assert compare.json()["requested_base_sha"] == BASE
    assert len(dispatched) == 2


@pytest.mark.parametrize("payload", [{"head_sha": "not-a-sha"}, {"head_sha": HEAD, "base_sha": HEAD}])
def test_invalid_shas_are_rejected(client, owner, dispatched, payload):
    _, project, headers = owner
    response = client.post(f"/api/projects/{project.id}/impact", json=payload, headers=headers)
    assert response.status_code == 422
    assert dispatched == []


def test_other_users_project_is_not_found(client, db_session, owner, dispatched):
    _, project, _ = owner
    stranger = make_user(db_session, github_id=2002, username="other")
    headers = {"Authorization": f"Bearer {make_session(db_session, stranger)}"}
    assert client.post(f"/api/projects/{project.id}/impact", json={"head_sha": HEAD}, headers=headers).status_code == 404
    assert client.get(f"/api/projects/{project.id}/impact", headers=headers).status_code == 404


def test_queue_outage_marks_the_analysis_failed_so_it_can_be_retried(client, owner, monkeypatch):
    from app.routes import change_impact as route

    _, project, headers = owner

    def broken(db, analysis):
        raise ConnectionError("redis down")

    monkeypatch.setattr(route, "dispatch_impact_analysis", broken)
    response = client.post(f"/api/projects/{project.id}/impact", json={"head_sha": HEAD}, headers=headers)
    assert response.status_code == 503

    listed = client.get(f"/api/projects/{project.id}/impact", headers=headers).json()
    assert listed[0]["status"] == "failed"

    monkeypatch.setattr(route, "dispatch_impact_analysis", lambda db, a: None)
    retry = client.post(f"/api/projects/{project.id}/impact", json={"head_sha": HEAD}, headers=headers)
    assert retry.status_code == 202 and retry.json()["reused"] is False


# ----------------------------------------------------------------------
# Worker task
# ----------------------------------------------------------------------


def _grammars_available() -> bool:
    try:
        from tree_sitter_language_pack import get_parser

        get_parser("python")
        return True
    except Exception:
        return False


class FakeDiffService:
    def __init__(self, files):
        self.files = files

    def get_commit_parents(self, owner, repository, sha, token):
        assert (owner, repository, sha) == ("dev", "api", HEAD)
        return [BASE]

    def compare(self, owner, repository, base, head, token):
        assert (base, head) == (BASE, HEAD)
        return {"files": self.files, "merge_base_sha": BASE, "ahead_by": 1, "truncated": False}


@pytest.mark.skipif(not _grammars_available(), reason="tree-sitter grammars not downloadable")
def test_task_compares_head_with_its_parent_and_stores_the_report(db_session, owner, monkeypatch, tmp_path):
    from app.models.change_impact_analysis import ChangeImpactAnalysis
    from app.services.change_impact_service import ChangeImpactService
    from app.workers.change_impact import tasks

    _, project, _ = owner
    analysis, _ = ChangeImpactService(db_session).queue(project=project, head_sha=HEAD)
    analysis_id = analysis.id  # the task closes the shared session

    roots = {}
    for sha, body in ((BASE, "def area(w):\n    return w * w\n"),
                      (HEAD, "def area(w, h):\n    return w * h\n")):
        root = tmp_path / sha[:1] / "extracted" / "repo"
        root.mkdir(parents=True)
        (root / "geo.py").write_text(body, encoding="utf-8")
        (root / "app.py").write_text("from geo import area\n\n\ndef total():\n    return area(2)\n",
                                     encoding="utf-8")
        roots[sha] = root

    class Snapshots:
        cleaned = []
        skipped = []

        def download_snapshot(self, owner, name, sha, token):
            return roots[sha]

        def cleanup_snapshot(self, directory):
            self.cleaned.append(Path(directory))

    async def token(_):
        return "token"

    monkeypatch.setattr(tasks, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(tasks, "generate_installation_token", token)
    monkeypatch.setattr(tasks, "refresh_full_name", lambda db, repo, tok: "dev/api")
    monkeypatch.setattr(tasks, "GitHubTreeSnapshotService", Snapshots)
    monkeypatch.setattr(tasks, "GitHubDiffService",
                        lambda: FakeDiffService([FileChange(path="geo.py", status="modified")]))

    tasks.analyze_change_impact.run(analysis_id)

    stored = db_session.get(ChangeImpactAnalysis, analysis_id)
    assert stored.status == "completed", stored.failure_reason
    assert stored.base_sha == BASE
    assert stored.summary["at_risk"] == 1
    assert stored.result["obligations"][0]["qualname"] == "total"
    assert len(Snapshots.cleaned) == 2


def test_task_reports_github_errors_to_the_user_without_retrying(db_session, owner, monkeypatch):
    from app.models.change_impact_analysis import ChangeImpactAnalysis
    from app.services.change_impact_service import ChangeImpactService
    from app.services.github_diff_service import GitHubDiffError
    from app.workers.change_impact import tasks

    _, project, _ = owner
    analysis, _ = ChangeImpactService(db_session).queue(project=project, head_sha=HEAD)
    analysis_id = analysis.id

    class MissingCommit(FakeDiffService):
        def get_commit_parents(self, *args):
            raise GitHubDiffError("GitHub could not find that commit in the repository.")

    async def token(_):
        return "token"

    monkeypatch.setattr(tasks, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(tasks, "generate_installation_token", token)
    monkeypatch.setattr(tasks, "refresh_full_name", lambda db, repo, tok: "dev/api")
    monkeypatch.setattr(tasks, "GitHubDiffService", lambda: MissingCommit([]))

    tasks.analyze_change_impact.run(analysis_id)

    stored = db_session.get(ChangeImpactAnalysis, analysis_id)
    assert stored.status == "failed"
    assert stored.attempt_count == 1
    assert stored.failure_reason == "GitHub could not find that commit in the repository."


def test_compare_pages_through_files_and_normalises_them():
    from app.services.github_diff_service import GitHubDiffService

    pages = {
        1: {"merge_base_commit": {"sha": BASE}, "ahead_by": 3,
            "files": [{"filename": f"f{i}.py", "status": "modified", "patch": "@@ -1 +1 @@"} for i in range(100)]},
        2: {"files": [{"filename": "new.py", "previous_filename": "old.py", "status": "renamed",
                       "additions": 2, "deletions": 1}]},
    }

    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    class Client:
        def get(self, url, params=None, **kwargs):
            assert url.endswith(f"/compare/{BASE}...{HEAD}")
            return Response(pages[params["page"]])

    result = GitHubDiffService(client=Client()).compare("dev", "api", BASE, HEAD, "t")
    assert len(result["files"]) == 101 and result["merge_base_sha"] == BASE
    renamed = result["files"][-1]
    assert (renamed.path, renamed.base_path, renamed.status) == ("new.py", "old.py", "renamed")


@pytest.mark.skipif(not _grammars_available(), reason="tree-sitter grammars not downloadable")
def test_graph_builder_writes_calls_with_existing_node_ids(tmp_path):
    from ai_services.change_impact.code_index import CodeIndex
    from ai_services.graph.graph_builder import GraphBuilder

    (tmp_path / "geo.py").write_text("class Shape:\n    def area(self):\n        return 1\n\n\n"
                                     "class Square(Shape):\n    def area(self):\n        return 4\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("from geo import Square\n\n\ndef total():\n    return Square().area()\n",
                                     encoding="utf-8")

    class FakeClient:
        writes = []

        def execute_write(self, query, params=None):
            self.writes.append((query, params))

    builder = GraphBuilder(FakeClient())
    counts = builder.create_code_relations(7, 3, CodeIndex.from_directory(tmp_path))

    assert counts == {"CALLS": 1, "INSTANTIATES": 1, "INHERITS": 1, "OVERRIDES": 1}
    rows = {q.split("MERGE (source)-[r:")[1].split("]")[0]: p["rows"] for q, p in FakeClient.writes}
    assert rows["CALLS"][0]["source"] == "function:7:3:app.py:total:4"
    assert rows["CALLS"][0]["target"] == "method:7:3:geo.py:area:7"
    assert rows["OVERRIDES"][0]["target"] == "method:7:3:geo.py:area:2"
