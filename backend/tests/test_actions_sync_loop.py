"""The CI sync endpoint must not regenerate on RegForge's own doc commits."""

from app.models.project_documentation import ProjectDocumentation
from app.services.project_token_service import ProjectTokenService

from conftest import make_project_with_version, make_user


def _auth(db_session):
    user = make_user(db_session)
    project, _ = make_project_with_version(db_session, user)
    return project, {"Authorization": f"Bearer {ProjectTokenService.generate_token(project)}"}


def test_skips_commit_whose_message_says_via_regforge(client, db_session):
    project, headers = _auth(db_session)
    r = client.post("/api/actions/documentation/sync", headers=headers, json={
        "commit_sha": "f738bc2aaaa", "branch": "main",
        "commit_message": "docs: update repository documentation (v3) via RegForge AI",
    })
    assert r.status_code == 200
    assert r.json()["status"] == "skipped"


def test_skips_commit_sha_that_regforge_pushed(client, db_session):
    project, headers = _auth(db_session)
    doc = db_session.query(ProjectDocumentation).filter_by(project_id=project.id).one()
    doc.committed_commit_sha = "abc1234def"
    db_session.commit()
    # Old workflow copies don't send the message; the SHA check still catches it.
    r = client.post("/api/actions/documentation/sync", headers=headers,
                    json={"commit_sha": "abc1234def", "branch": "main"})
    assert r.json()["status"] == "skipped"
