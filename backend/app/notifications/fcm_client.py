"""Thin wrapper around Firebase Admin messaging.

Push is optional: when FIREBASE_CREDENTIALS_PATH is unset or the file is
missing, `is_configured()` returns False and callers skip delivery. The
notification itself is still persisted, so the app shows it on next open.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)

# Must match the channels the app creates (local_notification_service.dart).
ANDROID_CHANNEL_ID = "regforge_ready"
SMALL_ICON = "ic_stat_regforge"

_init_lock = threading.Lock()
_app = None
_init_failed = False


@dataclass
class PushResult:
    sent: int = 0
    invalid_tokens: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _credentials_path() -> Path | None:
    raw = (settings.FIREBASE_CREDENTIALS_PATH or "").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = Path.cwd() / path
    return path


def _get_app():
    """Initialise firebase_admin once per process; None if push is disabled."""
    global _app, _init_failed
    if _app is not None or _init_failed:
        return _app
    with _init_lock:
        if _app is not None or _init_failed:
            return _app
        path = _credentials_path()
        if path is None:
            _init_failed = True
            logger.info("FCM push disabled: FIREBASE_CREDENTIALS_PATH is not set.")
            return None
        if not path.exists():
            _init_failed = True
            logger.warning("FCM push disabled: credentials file not found at %s", path)
            return None
        try:
            import firebase_admin
            from firebase_admin import credentials

            _app = firebase_admin.initialize_app(
                credentials.Certificate(str(path)), name="regforge-push"
            )
            logger.info("FCM push enabled.")
        except Exception:
            _init_failed = True
            logger.exception("FCM push disabled: failed to initialise Firebase Admin.")
        return _app


def is_configured() -> bool:
    return _get_app() is not None


def send_to_tokens(
    tokens: list[str],
    *,
    title: str,
    body: str,
    data: dict[str, str],
    collapse_key: str,
    channel_id: str = ANDROID_CHANNEL_ID,
    sound: str | None = None,
    color: str | None = None,
    image_url: str | None = None,
) -> PushResult:
    """Send one notification to many device tokens.

    `collapse_key` is used as the Android notification tag and APNs collapse
    id, so a redelivered message replaces the previous one on the device
    instead of stacking a duplicate.
    """
    result = PushResult()
    app = _get_app()
    if app is None or not tokens:
        return result

    from firebase_admin import messaging

    message = messaging.MulticastMessage(
        tokens=tokens,
        notification=messaging.Notification(title=title, body=body),
        data=data,
        android=messaging.AndroidConfig(
            # High priority so the message wakes a dozing/locked device.
            priority="high",
            collapse_key=collapse_key[:64],
            notification=messaging.AndroidNotification(
                channel_id=channel_id,
                tag=collapse_key,
                click_action="FLUTTER_NOTIFICATION_CLICK",
                icon=SMALL_ICON,
                color=color,
                # Sound file name in res/raw (Android < 8; 8+ uses the channel).
                sound=sound,
                # Status badge shown on the right (expands to a picture).
                image=image_url,
            ),
        ),
        apns=messaging.APNSConfig(
            headers={"apns-priority": "10", "apns-collapse-id": collapse_key[:64]},
            payload=messaging.APNSPayload(aps=messaging.Aps(sound="default")),
        ),
    )

    try:
        response = messaging.send_each_for_multicast(message, app=app)
    except Exception as exc:  # network / auth failure for the whole batch
        logger.exception("FCM multicast send failed.")
        result.errors.append(type(exc).__name__)
        return result

    for token, item in zip(tokens, response.responses):
        if item.success:
            result.sent += 1
            continue
        exc = item.exception
        name = type(exc).__name__ if exc else "UnknownError"
        # Tokens that will never work again: app uninstalled, token rotated,
        # or registered against a different Firebase project.
        if name in ("UnregisteredError", "SenderIdMismatchError") or (
            exc is not None and getattr(exc, "code", "") in ("NOT_FOUND", "INVALID_ARGUMENT")
            and "registration" in str(exc).lower()
        ):
            result.invalid_tokens.append(token)
        else:
            result.errors.append(name)
    return result
