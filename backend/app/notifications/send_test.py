"""Send a styled test push to a user's registered devices (nothing is stored).

    python -m app.notifications.send_test <github_username> [ready|failed|both]

Used to preview the notification sound, icon and badge on a phone without
running a full documentation generation. Taps open the user's latest
documentation version.
"""

from __future__ import annotations

import sys
import time

import app.models  # noqa: F401  (register all tables)
from app.models.documentation_version import DocumentationVersion
from app.models.mobile_device import MobileDevice
from app.models.project import Project
from app.models.project_documentation import ProjectDocumentation
from app.models.user import User
from app.notifications import fcm_client
from app.notifications.service import (
    DOCUMENTATION_FAILED,
    DOCUMENTATION_READY,
    PUSH_STYLES,
    _status_image_url,
    documentation_route,
)
from app.supabase_db.session import SessionLocal


def main(username: str, which: str) -> int:
    if not fcm_client.is_configured():
        print("FCM is not configured (FIREBASE_CREDENTIALS_PATH).")
        return 1
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.github_username == username).first()
        if user is None:
            print(f"No user {username!r}.")
            return 1
        tokens = [
            t for (t,) in db.query(MobileDevice.fcm_token)
            .filter(MobileDevice.user_id == user.id, MobileDevice.is_active.is_(True))
        ]
        if not tokens:
            print("User has no registered phone.")
            return 1
        latest = (
            db.query(DocumentationVersion, ProjectDocumentation)
            .join(ProjectDocumentation, ProjectDocumentation.id == DocumentationVersion.documentation_id)
            .join(Project, Project.id == ProjectDocumentation.project_id)
            .filter(Project.user_id == user.id)
            .order_by(DocumentationVersion.created_at.desc())
            .first()
        )
    finally:
        db.close()

    data = {"type": "", "notification_id": "", "route": "/notifications"}
    if latest is not None:
        version, doc = latest
        data.update(
            project_id=str(doc.project_id),
            documentation_id=str(doc.id),
            version_id=str(version.id),
            route=documentation_route(doc.project_id, version.id),
        )

    kinds = [DOCUMENTATION_READY, DOCUMENTATION_FAILED] if which == "both" else (
        [DOCUMENTATION_FAILED] if which == "failed" else [DOCUMENTATION_READY]
    )
    for i, kind in enumerate(kinds):
        if i:
            time.sleep(15)
        style = PUSH_STYLES[kind]
        ready = kind == DOCUMENTATION_READY
        result = fcm_client.send_to_tokens(
            tokens,
            title="Test: documentation ready" if ready else "Test: documentation failed",
            body="This is how RegForge tells you a document is ready. Tap to open it."
            if ready else "This is how RegForge tells you a generation failed. Tap to see why.",
            data={**data, "type": kind},
            collapse_key=f"test-{kind}",
            channel_id=style["channel_id"],
            sound=style["sound"],
            color=style["color"],
            image_url=_status_image_url(style["image"]),
        )
        print(f"{kind}: sent={result.sent} invalid={len(result.invalid_tokens)} errors={result.errors}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "both"))
