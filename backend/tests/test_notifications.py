"""Notification recording, de-duplication, push delivery and the mobile API."""

from app.models.mobile_device import MobileDevice
from app.models.user_notification import UserNotification
from app.notifications import fcm_client, service
from app.notifications.fcm_client import PushResult

from conftest import make_project_with_version, make_session, make_user


def test_ready_notification_is_recorded_once(db_session, monkeypatch):
    monkeypatch.setattr(fcm_client, "is_configured", lambda: False)
    user = make_user(db_session)
    project, version = make_project_with_version(db_session, user)

    first = service.notify_documentation_result(db_session, version.id, succeeded=True)
    second = service.notify_documentation_result(db_session, version.id, succeeded=True)

    assert first is not None
    assert second is None, "a retried/redelivered task must not create a duplicate"
    rows = db_session.query(UserNotification).all()
    assert len(rows) == 1
    n = rows[0]
    assert n.user_id == user.id
    assert n.type == "documentation_ready"
    assert n.project_id == project.id and n.version_id == version.id
    assert n.repository_name == "dev/api"
    assert "a1b2c3d" in n.body
    assert n.dedupe_key == f"doc-version-{version.id}-ready"


def test_failed_outcome_is_a_separate_notification(db_session, monkeypatch):
    monkeypatch.setattr(fcm_client, "is_configured", lambda: False)
    user = make_user(db_session)
    _, version = make_project_with_version(db_session, user, status="failed")

    service.notify_documentation_result(db_session, version.id, succeeded=False)
    n = db_session.query(UserNotification).one()
    assert n.type == "documentation_failed"
    assert n.title.startswith("Documentation failed")


def test_push_sends_string_data_and_deactivates_invalid_tokens(db_session, monkeypatch):
    user = make_user(db_session)
    project, version = make_project_with_version(db_session, user)
    service.register_device(db_session, user_id=user.id, fcm_token="good-token-" + "x" * 20, platform="android", app_version="1.1.0")
    service.register_device(db_session, user_id=user.id, fcm_token="dead-token-" + "x" * 20, platform="android", app_version="1.1.0")

    captured = {}

    def fake_send(tokens, *, title, body, data, collapse_key, **style):
        captured.update(tokens=tokens, data=data, collapse_key=collapse_key, title=title, style=style)
        return PushResult(sent=1, invalid_tokens=["dead-token-" + "x" * 20])

    monkeypatch.setattr(fcm_client, "is_configured", lambda: True)
    monkeypatch.setattr(fcm_client, "send_to_tokens", fake_send)

    n = service.notify_documentation_result(db_session, version.id, succeeded=True)

    assert sorted(captured["tokens"]) == sorted(["good-token-" + "x" * 20, "dead-token-" + "x" * 20])
    # FCM rejects non-string data values; the app deep-links from these.
    assert all(isinstance(v, str) for v in captured["data"].values())
    assert captured["data"]["route"] == f"/documentations/project/{project.id}/version/{version.id}"
    assert captured["data"]["version_id"] == str(version.id)
    assert captured["collapse_key"] == n.dedupe_key
    # Ready => its own channel/sound (set up in the app) and green accent.
    assert captured["style"]["channel_id"] == "regforge_ready"
    assert captured["style"]["sound"] == "regforge_ready"
    assert captured["style"]["color"] == "#16A34A"
    db_session.refresh(n)
    assert n.push_sent_count == 1
    dead = db_session.query(MobileDevice).filter_by(fcm_token="dead-token-" + "x" * 20).one()
    assert dead.is_active is False


def test_push_skipped_when_user_has_no_devices(db_session, monkeypatch):
    user = make_user(db_session)
    _, version = make_project_with_version(db_session, user)
    monkeypatch.setattr(fcm_client, "is_configured", lambda: True)

    def must_not_send(*a, **k):
        raise AssertionError("should not send without devices")

    monkeypatch.setattr(fcm_client, "send_to_tokens", must_not_send)
    assert service.notify_documentation_result(db_session, version.id, succeeded=True) is not None


def test_missing_version_is_ignored(db_session):
    assert service.notify_documentation_result(db_session, 999999, succeeded=True) is None


def test_device_token_moves_to_new_user_on_relogin(db_session):
    a = make_user(db_session, github_id=1, username="a")
    b = make_user(db_session, github_id=2, username="b")
    token = "shared-install-token-" + "y" * 20
    service.register_device(db_session, user_id=a.id, fcm_token=token, platform="android", app_version=None)
    service.register_device(db_session, user_id=b.id, fcm_token=token, platform="android", app_version=None)
    device = db_session.query(MobileDevice).one()
    assert device.user_id == b.id and device.is_active


# ------------------------------------------------------------------ HTTP API

def test_notification_api_requires_session(client):
    assert client.get("/api/notifications").status_code == 401
    assert client.post("/api/notifications/devices", json={"fcm_token": "t" * 30, "platform": "android"}).status_code == 401


def test_register_list_and_read_flow(client, db_session, monkeypatch):
    monkeypatch.setattr(fcm_client, "is_configured", lambda: False)
    user = make_user(db_session)
    sid = make_session(db_session, user)
    headers = {"Authorization": f"Bearer {sid}"}
    project, version = make_project_with_version(db_session, user)

    r = client.post(
        "/api/notifications/devices",
        json={"fcm_token": "f" * 40, "platform": "android", "app_version": "1.1.0"},
        headers=headers,
    )
    assert r.status_code == 201
    assert r.json() == {"id": 1, "registered": True, "push_enabled": False}

    service.notify_documentation_result(db_session, version.id, succeeded=True)

    feed = client.get("/api/notifications", headers=headers).json()
    assert feed["unread_count"] == 1
    item = feed["notifications"][0]
    assert item["route"] == f"/documentations/project/{project.id}/version/{version.id}"
    assert item["is_read"] is False

    r = client.post(f"/api/notifications/{item['id']}/read", headers=headers)
    assert r.status_code == 200 and r.json()["is_read"] is True
    assert client.get("/api/notifications", headers=headers).json()["unread_count"] == 0

    r = client.post("/api/notifications/devices/unregister", json={"fcm_token": "f" * 40}, headers=headers)
    assert r.json() == {"unregistered": True}


def test_users_cannot_read_each_others_notifications(client, db_session, monkeypatch):
    monkeypatch.setattr(fcm_client, "is_configured", lambda: False)
    owner = make_user(db_session, github_id=1, username="owner")
    other = make_user(db_session, github_id=2, username="other")
    _, version = make_project_with_version(db_session, owner)
    n = service.notify_documentation_result(db_session, version.id, succeeded=True)

    other_headers = {"Authorization": f"Bearer {make_session(db_session, other)}"}
    assert client.get("/api/notifications", headers=other_headers).json()["notifications"] == []
    assert client.post(f"/api/notifications/{n.id}/read", headers=other_headers).status_code == 404


def test_invalid_platform_rejected(client, db_session):
    user = make_user(db_session)
    headers = {"Authorization": f"Bearer {make_session(db_session, user)}"}
    r = client.post("/api/notifications/devices", json={"fcm_token": "f" * 40, "platform": "symbian"}, headers=headers)
    assert r.status_code == 422
