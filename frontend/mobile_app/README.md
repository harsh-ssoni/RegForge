# RegForge Mobile

The Flutter companion app for RegForge. It gets a push notification when
documentation for one of your repositories finishes generating, even with the
phone locked or the app closed, and opens that document when you tap it. You
can then review, edit, approve and commit the documentation to GitHub, or
regenerate it.

The app has no documentation pipeline of its own. Everything it shows comes
from the same FastAPI backend and Supabase PostgreSQL records that the web
dashboard uses.

## Features

| Area | What it does | Backend API |
|---|---|---|
| Sign-in | GitHub OAuth in an in-app WebView; session kept in Android Keystore / iOS Keychain; expired sessions return you to sign-in | `/api/auth/github/*`, `/api/users/me` |
| Dashboard | Activity, running jobs, Ollama status | `/api/overview/telemetry` |
| Projects | Projects and connected repositories, run analysis, **generate / regenerate documentation**, open latest docs, stale-docs alert | `/api/projects/*`, `/api/github/repositories` |
| Docs | Catalog, rendered Markdown, version history, live generation status, edit, **approve & commit to GitHub**, retry failed runs | `/api/documentation/*`, `/api/projects/{id}/documentation/*` |
| Alerts | Server-side notification feed with read state; push notifications with deep links | `/api/notifications*` |
| System Health | Status of API, worker, PostgreSQL, Redis, Qdrant, Neo4j and Ollama; job and error stats | `/api/monitoring/status` |

## How a notification reaches the phone

```
Celery worker finishes a job
  └─ notify_documentation_result()  (backend/app/notifications/service.py)
       ├─ inserts user_notifications row (unique dedupe_key: one per version+outcome)
       └─ FCM send to the user's registered devices (high priority, channel regforge_documentation)
            ├─ app killed / background / phone locked → Android shows it
            │     tap → getInitialMessage / onMessageOpenedApp
            └─ app in foreground → shown via flutter_local_notifications
                  tap → onDidReceiveNotificationResponse
  └─ all taps → DeepLinks.fromData() validates the route
               → pendingDeepLinkProvider → opened once signed in
               → /documentations/project/{projectId}/version/{versionId}
```

If push isn't configured, or the phone was offline, the notification still
appears in the Alerts tab. The feed is stored server-side.

## Run it

Requires Flutter ≥ 3.47 (Dart 3.14).

```powershell
cd frontend\mobile_app
flutter pub get
copy env_profiles\emulator.example.json env_profiles\emulator.json
flutter run --dart-define-from-file=env_profiles/emulator.json
```

Environment profiles (`env_profiles/*.json`, gitignored; copy from `*.example.json`):

| Profile | `API_BASE_URL` | Use |
|---|---|---|
| `emulator.json` | `http://10.0.2.2:8001` | Android emulator; 10.0.2.2 is the host machine |
| `device.json` | your ngrok HTTPS URL, or `http://<LAN-IP>:8001` | Physical phone |
| `production.json` | your HTTPS API | Release builds |

Without a profile the app falls back to `10.0.2.2:8001` on Android and
`127.0.0.1:8001` elsewhere.

### Signing in from a physical phone

GitHub OAuth redirects to `GITHUB_OAUTH_REDIRECT_URI`, and the phone must be
able to reach that address. For the demo, expose the backend with ngrok and use
the same URL everywhere:

```powershell
ngrok http 8001
# backend/.env:   GITHUB_OAUTH_REDIRECT_URI=https://<id>.ngrok-free.app/api/auth/github/callback
# GitHub OAuth App settings: the same callback URL
# env_profiles/device.json: "API_BASE_URL": "https://<id>.ngrok-free.app"
```

The GitHub App webhook URL can use the same tunnel:
`https://<id>.ngrok-free.app/api/webhooks/github`.

## Push notifications (Firebase Cloud Messaging)

Push needs a Firebase project. Without one the app still builds and runs. The
Profile screen shows "Push Notifications: Unavailable" and alerts appear only
in the Alerts tab.

1. Create a project at https://console.firebase.google.com.
2. **Add an Android app** with package name `com.regforge.mobile` and download
   `google-services.json` to `frontend/mobile_app/android/app/` (gitignored).
   The Gradle build applies the Google Services plugin automatically once the
   file exists.
3. **Backend credentials**: Project settings → Service accounts → *Generate new
   private key*. Save it as `backend/secrets/firebase-service-account.json` and
   set `FIREBASE_CREDENTIALS_PATH=secrets/firebase-service-account.json` in
   `backend/.env`. Restart the backend and worker.
4. Run the app, sign in, and allow notifications when Android 13+ asks.
   Profile → Push Notifications should read **On**.

iOS also needs an APNs key uploaded to Firebase and
`ios/Runner/GoogleService-Info.plist`. iOS was not built or tested here.

## Tests

```powershell
flutter analyze
flutter test
```

Unit tests cover the models (aligned with the real backend payloads),
deep-link validation, notification payload decoding, the Dio auth and error
interceptors, the auth state machine (including session expiry and push hooks),
and splash/login smoke tests.

## Manual end-to-end check

1. Start the stack (`podman compose up -d`, see `docs/PODMAN.md`) and ngrok.
2. Install on the phone: `flutter run --release --dart-define-from-file=env_profiles/device.json`.
3. Sign in, open a project → **Run Analysis** → **Generate documentation**.
4. Lock the phone. When the worker finishes, a "Documentation ready" notification
   appears on the lock screen.
5. Tap it, unlock, and the app opens on that document version.
6. Repeat with the app swiped away (killed) and in the foreground.
7. **Approve & Commit** pushes the README to the repository.
