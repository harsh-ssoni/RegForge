"""A second tap must not queue a duplicate generation (regression: v4 + v5)."""

import pytest

from app.documentation.services.documentation_service import DocumentationService
from app.models.project_analysis import ProjectAnalysis

from conftest import make_project_with_version, make_user


def test_second_analysis_of_same_commit_cannot_queue_a_duplicate(db_session):
    user = make_user(db_session)
    project, first_version = make_project_with_version(db_session, user, status="generating")

    # The double tap re-analysed the same commit, giving a new analysis id.
    second_analysis = ProjectAnalysis(
        project_id=project.id, commit_sha=first_version.source_commit_sha,
        analysis_number=2, status="completed",
    )
    db_session.add(second_analysis)
    db_session.commit()

    with pytest.raises(ValueError, match="already being generated"):
        DocumentationService(db_session).queue_generation(project=project, analysis=second_analysis)


def test_new_generation_allowed_once_previous_finished(db_session):
    user = make_user(db_session)
    project, version = make_project_with_version(db_session, user, status="ready")
    analysis = db_session.get(ProjectAnalysis, version.analysis_id)
    _, new_version, _ = DocumentationService(db_session).queue_generation(project=project, analysis=analysis)
    assert new_version.version_number == 2


def test_already_indexed_commit_is_not_re_embedded(monkeypatch, tmp_path):
    """Retries/regenerations of the same commit skip the slow embedding step."""
    from types import SimpleNamespace

    from ai_services.qdrant import revision_indexing_service as idx

    (tmp_path / "app.py").write_text("def hello():\n    return 1\n")
    monkeypatch.setattr(idx, "get_embedding_dimension", lambda: 1024)
    monkeypatch.setattr(idx, "ensure_collection", lambda dim: "chunks")
    monkeypatch.setattr(idx, "_ensure_payload_indexes", lambda name: None)
    monkeypatch.setattr(idx, "get_qdrant_client", lambda: SimpleNamespace(count=lambda **k: SimpleNamespace(count=999)))

    def must_not_embed(texts):
        raise AssertionError("re-embedded an already indexed commit")

    monkeypatch.setattr(idx, "embed_texts", must_not_embed)
    result = idx.index_revision_snapshot(
        project_id=1, repository_id=1, github_repository_id=1, analysis_id=1,
        commit_sha="a" * 40, snapshot_root=tmp_path,
    )
    assert result["chunks_indexed"] == 0 and result["skipped_already_indexed"] == 999
