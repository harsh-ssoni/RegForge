"""Records documentation-lifecycle notifications and pushes them to devices."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.documentation_version import DocumentationVersion
from app.models.github_repositories import GitHubRepository
from app.models.mobile_device import MobileDevice
from app.models.project import Project
from app.models.project_documentation import ProjectDocumentation
from app.models.user_notification import UserNotification
from app.notifications import fcm_client
from app.observability import metrics

logger = logging.getLogger(__name__)

DOCUMENTATION_READY = "documentation_ready"
DOCUMENTATION_FAILED = "documentation_failed"

# Per-outcome look and sound; channel ids/sounds exist in the Android app.
PUSH_STYLES = {
    DOCUMENTATION_READY: {"channel_id": "regforge_ready", "sound": "regforge_ready", "color": "#16A34A", "image": "ready.png"},
    DOCUMENTATION_FAILED: {"channel_id": "regforge_failed", "sound": "regforge_failed", "color": "#D94A4A", "image": "failed.png"},
}


def _status_image_url(file_name: str) -> str | None:
    """Public URL of the status badge, fetched by the phone. Needs
    PUBLIC_BASE_URL (e.g. the ngrok address); without it no image is sent."""
    from app.core.config import settings

    base = (settings.PUBLIC_BASE_URL or "").rstrip("/")
    return f"{base}/static/notifications/{file_name}" if base.startswith("https://") else None


def documentation_route(project_id: int, version_id: int) -> str:
    """In-app route opened when the notification is tapped."""
    return f"/documentations/project/{project_id}/version/{version_id}"


def register_device(
    db: Session, *, user_id: int, fcm_token: str, platform: str, app_version: str | None
) -> MobileDevice:
    """Upsert a device token. A token re-registered by a different user moves
    to that user (same physical install, new sign-in)."""
    now = datetime.now(timezone.utc)
    device = db.query(MobileDevice).filter(MobileDevice.fcm_token == fcm_token).first()
    if device is None:
        device = MobileDevice(
            user_id=user_id,
            fcm_token=fcm_token,
            platform=platform,
            app_version=app_version,
            is_active=True,
            last_seen_at=now,
        )
        db.add(device)
    else:
        device.user_id = user_id
        device.platform = platform
        device.app_version = app_version
        device.is_active = True
        device.last_seen_at = now
    db.commit()
    db.refresh(device)
    return device


def unregister_device(db: Session, *, user_id: int, fcm_token: str) -> bool:
    device = (
        db.query(MobileDevice)
        .filter(MobileDevice.fcm_token == fcm_token, MobileDevice.user_id == user_id)
        .first()
    )
    if device is None:
        return False
    device.is_active = False
    db.commit()
    return True


def notify_documentation_result(db: Session, version_id: int, *, succeeded: bool) -> UserNotification | None:
    """Create (once) and push the notification for a finished generation.

    Safe to call repeatedly for the same version and outcome: the unique
    dedupe_key turns a second call into a no-op, so Celery retries or
    redeliveries never produce duplicate notifications.
    """
    row = (
        db.query(DocumentationVersion, ProjectDocumentation, Project, GitHubRepository)
        .join(ProjectDocumentation, ProjectDocumentation.id == DocumentationVersion.documentation_id)
        .join(Project, Project.id == ProjectDocumentation.project_id)
        .outerjoin(GitHubRepository, GitHubRepository.id == Project.repository_id)
        .filter(DocumentationVersion.id == version_id)
        .first()
    )
    if row is None:
        logger.warning("Notification skipped: documentation version %s not found.", version_id)
        return None
    version, documentation, project, repository = row

    repo_name = repository.full_name if repository else project.name
    short_sha = (version.source_commit_sha or "")[:7]
    kind = DOCUMENTATION_READY if succeeded else DOCUMENTATION_FAILED
    if succeeded:
        title = f"Documentation ready: {repo_name}"
        body = (
            f"Version v{version.version_number} for commit {short_sha} is ready. "
            "Tap to review and approve it."
        )
    else:
        title = f"Documentation failed: {repo_name}"
        body = (
            f"Generating v{version.version_number} for commit {short_sha} failed. "
            "Tap to see details and retry."
        )

    dedupe_key = f"doc-version-{version.id}-{'ready' if succeeded else 'failed'}"
    notification = UserNotification(
        user_id=project.user_id,
        type=kind,
        title=title[:200],
        body=body,
        project_id=project.id,
        documentation_id=documentation.id,
        version_id=version.id,
        repository_name=repo_name,
        dedupe_key=dedupe_key,
    )
    db.add(notification)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.info("Notification %s already recorded; not sending again.", dedupe_key)
        return None
    db.refresh(notification)

    _push(db, notification)
    return notification


def _push(db: Session, notification: UserNotification) -> None:
    if not fcm_client.is_configured():
        metrics.PUSH_NOTIFICATIONS.labels(outcome="disabled").inc()
        return

    tokens = [
        token
        for (token,) in db.query(MobileDevice.fcm_token)
        .filter(MobileDevice.user_id == notification.user_id, MobileDevice.is_active.is_(True))
        .all()
    ]
    if not tokens:
        metrics.PUSH_NOTIFICATIONS.labels(outcome="no_devices").inc()
        return

    # FCM data values must be strings.
    data = {
        "notification_id": str(notification.id),
        "type": notification.type,
        "project_id": str(notification.project_id or ""),
        "documentation_id": str(notification.documentation_id or ""),
        "version_id": str(notification.version_id or ""),
        "repository_name": notification.repository_name or "",
        "route": documentation_route(notification.project_id, notification.version_id)
        if notification.project_id and notification.version_id
        else "/notifications",
    }
    style = PUSH_STYLES.get(notification.type, PUSH_STYLES[DOCUMENTATION_READY])
    result = fcm_client.send_to_tokens(
        tokens,
        title=notification.title,
        body=notification.body,
        data=data,
        collapse_key=notification.dedupe_key,
        channel_id=style["channel_id"],
        sound=style["sound"],
        color=style["color"],
        image_url=_status_image_url(style["image"]),
    )

    if result.invalid_tokens:
        db.execute(
            update(MobileDevice)
            .where(MobileDevice.fcm_token.in_(result.invalid_tokens))
            .values(is_active=False)
        )
    notification.push_sent_count = result.sent
    notification.push_error = ", ".join(sorted(set(result.errors)))[:255] or None
    db.commit()

    metrics.PUSH_NOTIFICATIONS.labels(outcome="sent").inc(result.sent)
    if result.errors:
        metrics.PUSH_NOTIFICATIONS.labels(outcome="error").inc(len(result.errors))
    if result.invalid_tokens:
        metrics.PUSH_NOTIFICATIONS.labels(outcome="invalid_token").inc(len(result.invalid_tokens))
    logger.info(
        "Push %s: sent=%s invalid=%s errors=%s",
        notification.dedupe_key, result.sent, len(result.invalid_tokens), result.errors,
    )
